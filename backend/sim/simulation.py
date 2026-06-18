import asyncio
import copy
import random
import time
import uuid
from typing import AsyncIterator, Dict, List

from backend.sim.cooperative_search import (
    calculate_escape_area,
    plan_confirmation_route,
    plan_usv_search_routes,
    plan_usv_staging_points,
)
from backend.sim.entities import Position, TargetEstimate
from backend.sim.evaluator import Evaluation
from backend.sim.fusion import fuse_contacts
from backend.sim.magnetic import magnetic_anomaly
from backend.sim.motion import bearing_deg, destination, distance_m, move_platform
from backend.sim.scenario import (
    build_initial_state,
    clamp_to_bounds,
    in_bounds,
    load_scenario,
    meters_to_geodetic,
    normalized_to_geodetic,
)
from backend.sim.sonar import probability_area_from_contacts, search_sonar
from backend.sim.submarine import update_submarine
from backend.sim.tracker import TrackerState, update_tracker
from backend.sim.uav_planner import plan_sweep, plan_tracking_zigzag


UAV_COLORS = {
    "READY_HOME": "#E5E7EB",
    "LAUNCHING": "#22D3EE",
    "TRANSIT_TO_AREA": "#38BDF8",
    "TASK_SWEEP": "#2563EB",
    "RETURN_HOME": "#A855F7",
    "LANDING": "#FACC15",
    "CHARGING": "#22C55E",
    "LOW_ENERGY": "#F97316",
    "CRASH_USED": "#6B7280",
    "LOST": "#1F2937",
}


class Simulation:
    def __init__(self, config: Dict | None = None):
        self.config = copy.deepcopy(
            config or load_scenario(template_id="strait_blockade")
        )
        self.config["runtimeSeed"] = random.randrange(1, 2_147_483_647)
        self.rng = random.Random(self.config["runtimeSeed"])
        self.id = str(uuid.uuid4())
        self.started_at = time.time()
        self.detect_boats, self.attack_boat, self.target, self.uavs = build_initial_state(self.config)
        self.detect_boat = self.detect_boats[0]
        self.estimate = TargetEstimate()
        self.tracker = TrackerState()
        self.evaluator = Evaluation()
        self.time_s = 0.0
        self.phase = "INITIALIZATION"
        self.magnetic_points: List[Dict] = []
        self.last_sonar_contacts: List[Dict] = []
        self.sonar_contact_history: List[Dict] = []
        self.estimate_track: List[Dict] = []
        self.confidence_history: List[Dict] = []
        self.missile = None
        self.lost_tracking_s = 0.0
        self.last_contact_time_s = -1.0
        self.last_target_info_time_s = -1.0
        self.last_detector_id = None
        self.last_known_target_position = None
        self.last_known_target_heading_deg = None
        self.last_known_target_speed_mps = None
        self.escape_area = None
        self.escape_area_generation = 0
        self.cooperative_mode = "BARRIER_SEARCH"
        self.usv_search_routes: Dict[str, List[Position]] = {}
        self.usv_route_indices: Dict[str, int] = {}
        self.usv_staged: set[str] = set()
        self.usv_sweep_started = False
        self.last_usv_replan_time_s = -1.0
        self.was_track_fresh = False
        self.suspect_since_s = None
        self.confirmation_achieved = False
        self.maneuvered_recently = False
        self.coarse_sweep_completed = False
        self.fine_sweep_started = False
        self.supplement_started = False
        self.zigzag_tracking_started = False
        self.mission_outcome = "RUNNING"
        self.failure_reason = ""
        self.patrol_to_high_endpoint = {
            boat.id: index % 2 == 0 for index, boat in enumerate(self.detect_boats)
        }
        self.probability_area = {
            "center": self.config["area"]["center"],
            "radiusM": self.config["fusion"]["initialProbabilityRadiusM"],
            "confidence": 0.0,
            "heat": [],
        }
        self._update_inventory()

    async def frames(
        self,
        run_event: asyncio.Event | None = None,
        step_lock: asyncio.Lock | None = None,
    ) -> AsyncIterator[Dict]:
        base_dt_s = self.config["simulation"].get("stepS", 20)
        max_time_s = self.config["simulation"].get("maxTimeS", 10800)
        realtime = self.config["simulation"].get("realtime", False)
        self.current_step_s = base_dt_s
        yield self.snapshot()
        while self.time_s < max_time_s and self.mission_outcome == "RUNNING":
            if run_event is not None:
                await run_event.wait()
            if step_lock is not None:
                async with step_lock:
                    if run_event is not None and not run_event.is_set():
                        continue
                    dt_s = self._current_step_s(base_dt_s)
                    dt_s = min(dt_s, max_time_s - self.time_s)
                    self.current_step_s = dt_s
                    next_frame = self.step(dt_s)
            else:
                dt_s = self._current_step_s(base_dt_s)
                dt_s = min(dt_s, max_time_s - self.time_s)
                self.current_step_s = dt_s
                next_frame = self.step(dt_s)
            yield next_frame
            if realtime:
                await asyncio.sleep(self.config["simulation"].get("pushIntervalS", 0.25))
            elif self.missile and self.missile.get("active"):
                await asyncio.sleep(self.config["simulation"].get("attackPushIntervalS", 0.35))
            elif self._uavs_active():
                await asyncio.sleep(
                    self.config["simulation"].get("uavPushIntervalS", 0.06)
                )
            else:
                await asyncio.sleep(self.config["simulation"].get("fastPushIntervalS", 0.01))

    def step(self, dt_s: float) -> Dict:
        self.time_s += dt_s
        self.maneuvered_recently = update_submarine(
            self.target, dt_s, self.config["submarine"], self.rng
        )
        self._guide_friendly_boats(dt_s)

        sonar_contacts = search_sonar(
            [*self.detect_boats, self.attack_boat], self.target, self.rng, self.config
        )
        for contact in sonar_contacts:
            contact["timeS"] = round(self.time_s, 1)
        self.last_sonar_contacts = sonar_contacts
        if sonar_contacts:
            self.last_contact_time_s = self.time_s
            self.target.exposure = min(1.0, self.target.exposure + 0.14)
        self.sonar_contact_history.extend(sonar_contacts)
        self.sonar_contact_history = self.sonar_contact_history[-120:]

        self._update_probability_area(sonar_contacts, dt_s)
        self.estimate = fuse_contacts(
            self.estimate,
            self.sonar_contact_history,
            self.magnetic_points,
            self.target,
            dt_s,
        )
        self._update_cooperative_mission(sonar_contacts, [])
        self._dispatch_uavs()
        new_magnetic_points = self._update_uavs(dt_s)
        self.magnetic_points.extend(new_magnetic_points)
        self.magnetic_points = self.magnetic_points[-140:]
        if new_magnetic_points:
            self.estimate = fuse_contacts(
                self.estimate,
                self.sonar_contact_history,
                self.magnetic_points,
                self.target,
                dt_s,
            )
        self.tracker = update_tracker(
            self.tracker, self.estimate, dt_s, self.config["tracker"]
        )
        self._update_cooperative_mission([], new_magnetic_points)
        self._assign_confirmed_uav_tracking()
        self._update_tracking_quality(dt_s)
        self._update_attack(dt_s)
        self.evaluator.update(
            self.time_s,
            sonar_contacts,
            self.estimate,
            self.tracker,
            self.config["tracker"],
        )
        self._record_series()
        self._update_inventory()
        self._evaluate_outcome()
        self.phase = self._task_phase()
        return self.snapshot()

    def _guide_friendly_boats(self, dt_s: float) -> None:
        if (
            self.cooperative_mode == "COOPERATIVE_TRACK"
            and self.estimate.position
        ):
            self._guide_cooperative_tracking(dt_s)
        elif self.escape_area:
            self._guide_escape_area_search(dt_s)
        else:
            patrol_segments = self.config["detect_usv"].get("patrol_segments_m")
            if patrol_segments:
                for index, boat in enumerate(self.detect_boats):
                    boat.status = "LINE_SONAR_PATROL"
                    boat.speed_mps = boat.sonar_speed_mps
                    target = self._line_patrol_target(boat, patrol_segments[index])
                    self._move_toward(boat, target, dt_s)
            else:
                patrol_centers = self._barrier_centers()
                radius = self.config["detect_usv"].get("local_search_radius_m", 4500)
                period = self.config["detect_usv"].get("search_circle_period_s", 10800)
                angle = (self.time_s / period * 360.0) % 360.0
                for index, (boat, center) in enumerate(
                    zip(self.detect_boats, patrol_centers)
                ):
                    if distance_m(boat.position, center) > radius * 1.5:
                        boat.status = "DEPLOY_TO_BLOCKADE"
                        boat.speed_mps = boat.default_speed_mps
                        target = center
                    else:
                        boat.status = "BARRIER_PATROL"
                        boat.speed_mps = boat.sonar_speed_mps
                        target = destination(center, angle + index * 120, radius)
                    self._move_toward(boat, target, dt_s)
            self.attack_boat.status = "AREA_STANDBY"
            self.attack_boat.speed_mps = 0.0

        for boat in [*self.detect_boats, self.attack_boat]:
            self._keep_vessel_in_water(boat)
        self._sync_home_uavs()

    def _guide_escape_area_search(self, dt_s: float) -> None:
        boats = [*self.detect_boats, self.attack_boat]
        if not self.usv_search_routes:
            self._prepare_usv_search_routes()
        for boat in boats:
            route = self.usv_search_routes.get(boat.id, [])
            index = self.usv_route_indices.get(boat.id, 0)
            if not route:
                continue
            if index >= len(route):
                index = 1 if len(route) > 1 else 0
            target = route[index]
            if not self.usv_sweep_started:
                boat.speed_mps = boat.default_speed_mps
                boat.status = "FORMATION_TRANSIT_TO_ESCAPE_AREA"
                if distance_m(boat.position, route[0]) <= self.config[
                    "cooperative_search"
                ]["arrivalToleranceM"]:
                    self.usv_staged.add(boat.id)
                    boat.position = route[0]
                    boat.track.append(boat.position)
                    boat.speed_mps = 0.0
                    boat.status = "FORMATION_HOLD_AT_STAGING"
                    continue
                target = route[0]
            else:
                index = max(1, index)
                target = route[index]
                boat.speed_mps = boat.sonar_speed_mps
                boat.status = "ASSIGNED_SECTOR_LAWNMOWER_SEARCH"
                if distance_m(boat.position, target) <= self.config[
                    "cooperative_search"
                ]["arrivalToleranceM"]:
                    index += 1
                    if index >= len(route):
                        index = 1
                    self.usv_route_indices[boat.id] = index
                    target = route[index]
            self._move_toward(boat, target, dt_s)
        if not self.usv_sweep_started and len(self.usv_staged) == len(boats):
            self.usv_sweep_started = True
            self.usv_route_indices = {boat.id: 1 for boat in boats}

    def _guide_cooperative_tracking(self, dt_s: float) -> None:
        center = self.estimate.position
        heading = self.estimate.heading_deg
        if heading is None:
            heading = self.escape_area["predictedHeadingDeg"]
        boats = [*self.detect_boats, self.attack_boat]
        detector = next(
            (boat for boat in boats if boat.id == self.last_detector_id),
            min(boats, key=lambda boat: distance_m(boat.position, center)),
        )
        detector_side = (
            90
            if ((bearing_deg(center, detector.position) - heading) % 360) < 180
            else -90
        )
        detector_target = destination(center, heading + detector_side, 1800)
        detector.status = "LATERAL_CONTACT_TRACK"
        detector.speed_mps = detector.sonar_speed_mps
        self._move_toward(detector, detector_target, dt_s)

        interceptors = [boat for boat in boats if boat is not detector]
        for index, boat in enumerate(interceptors):
            forward = destination(center, heading, 3200 + index * 700)
            side = -1 if index % 2 == 0 else 1
            target = destination(forward, heading + side * 90, 2200)
            boat.status = "FORWARD_ESCAPE_INTERCEPT"
            boat.speed_mps = min(boat.default_speed_mps, boat.max_speed_mps)
            self._move_toward(boat, target, dt_s)
        if self.tracker.attack_solution:
            self.attack_boat.status = "ATTACK_SOLUTION_READY"

    def _prepare_usv_search_routes(self) -> None:
        if not self.escape_area:
            return
        boats = [*self.detect_boats, self.attack_boat]
        center = Position(
            self.escape_area["center"]["lat"], self.escape_area["center"]["lon"]
        )
        heading = self.escape_area["predictedHeadingDeg"]
        config = self.config["cooperative_search"]
        staging = plan_usv_staging_points(
            center,
            self.escape_area["radiusM"],
            heading,
            len(boats),
            config["usvSeparationM"],
        )
        sweeps = plan_usv_search_routes(
            center,
            self.escape_area["radiusM"],
            heading,
            len(boats),
            config["usvLineSpacingM"],
        )
        self.usv_search_routes = {
            boat.id: [staging[index], *sweeps[index]]
            for index, boat in enumerate(boats)
        }
        self.usv_route_indices = {boat.id: 0 for boat in boats}
        self.usv_staged.clear()
        self.usv_sweep_started = False
        self.last_usv_replan_time_s = self.time_s
        self._retask_uavs_for_escape_area()

    def _retask_uavs_for_escape_area(self) -> None:
        replannable = {
            "FORWARD_ESCAPE_SEARCH",
            "WIDE_AREA_SUPPORT",
            "SUPPLEMENT_SWEEP",
            "TARGET_CONFIRM",
            "TARGET_TRACK",
            "TRACK_RELAY",
        }
        active_states = {"LAUNCHING", "TRANSIT_TO_AREA", "TASK_SWEEP"}
        candidates = [
            uav
            for uav in self.uavs
            if uav.task_type in replannable and uav.status in active_states
        ]
        for index, uav in enumerate(candidates):
            if uav.task_type in {"TARGET_CONFIRM", "TARGET_TRACK", "TRACK_RELAY"}:
                uav.task_type = (
                    "WIDE_AREA_SUPPORT"
                    if uav.home_type == "shore"
                    else "FORWARD_ESCAPE_SEARCH"
                )
            uav.task_generation = self.escape_area_generation
            uav.route = self._route_for_task(
                uav, uav.task_type, index, len(candidates)
            )
            uav.route_index = 0
            if uav.status != "LAUNCHING":
                self._set_uav_state(uav, "TRANSIT_TO_AREA")
                uav.speed_mps = uav.cruise_speed_mps

    def _barrier_centers(self) -> List[Position]:
        area = self.config["area"]
        normalized_positions = self.config["detect_usv"].get(
            "initial_positions_normalized"
        )
        if normalized_positions:
            return [
                normalized_to_geodetic(position, area)
                for position in normalized_positions
            ]
        bounds = area["bounds"]
        positions = self.config["detect_usv"].get(
            "initial_positions_m", [[18000, 42000], [40000, 42000], [62000, 42000]]
        )
        width = area.get("width_km", 80) * 1000
        height = area.get("height_km", 80) * 1000
        return [
            Position(
                bounds["south"]
                + (bounds["north"] - bounds["south"]) * y / height,
                bounds["west"] + (bounds["east"] - bounds["west"]) * x / width,
            )
            for x, y in positions
        ]

    def _line_patrol_target(
        self, boat, segment_m: list[list[float]]
    ) -> Position:
        low, high = segment_m
        use_high = self.patrol_to_high_endpoint[boat.id]
        endpoint = high if use_high else low
        target = meters_to_geodetic(endpoint, self.config["area"])
        if distance_m(boat.position, target) <= 250:
            use_high = not use_high
            self.patrol_to_high_endpoint[boat.id] = use_high
            target = meters_to_geodetic(
                high if use_high else low, self.config["area"]
            )
        return target

    def _move_toward(self, platform, target: Position, dt_s: float) -> None:
        remaining = distance_m(platform.position, target)
        desired_heading = bearing_deg(platform.position, target)
        step_distance = platform.speed_mps * dt_s
        predicted = (
            target
            if remaining <= max(60.0, step_distance)
            else destination(platform.position, desired_heading, step_distance)
        )
        minimum_separation = self.config["cooperative_search"].get(
            "minimumUsvSeparationM", 900
        )
        other_boats = [
            boat
            for boat in [*self.detect_boats, self.attack_boat]
            if boat is not platform
        ]
        conflict = min(
            other_boats,
            key=lambda boat: distance_m(predicted, boat.position),
            default=None,
        )
        if (
            conflict is not None
            and distance_m(predicted, conflict.position) < minimum_separation
        ):
            platform.heading_deg = bearing_deg(conflict.position, platform.position)
            move_platform(platform, dt_s)
            return
        if remaining <= max(60.0, step_distance):
            platform.position = target
            platform.track.append(platform.position)
            return
        platform.heading_deg = desired_heading
        move_platform(platform, dt_s)

    def _keep_vessel_in_water(self, vessel) -> None:
        water_bounds = self.config["area"].get(
            "water_bounds", self.config["area"]["bounds"]
        )
        clamped = clamp_to_bounds(vessel.position, water_bounds)
        if clamped.lat != vessel.position.lat or clamped.lon != vessel.position.lon:
            vessel.position = clamped
            center = Position(
                self.config["area"]["center"]["lat"],
                self.config["area"]["center"]["lon"],
            )
            vessel.heading_deg = bearing_deg(vessel.position, center)

    def _home_position(self, uav) -> Position:
        if uav.parent_id:
            parents = {boat.id: boat for boat in self.detect_boats}
            parents[self.attack_boat.id] = self.attack_boat
            parent = parents[uav.parent_id]
            return Position(parent.position.lat, parent.position.lon)
        base = self.config["uav"].get("shore_base_position", [3000, 70000])
        if self.config.get("coordinate_mode") == "geodetic":
            return meters_to_geodetic(base, self.config["area"])
        return Position(base[1], base[0])

    def _sync_home_uavs(self) -> None:
        for uav in self.uavs:
            if uav.status in {"READY_HOME", "CHARGING"}:
                uav.position = self._home_position(uav)
                uav.heading_deg = 0.0

    def _update_probability_area(self, contacts: List[Dict], dt_s: float) -> None:
        if contacts:
            base = probability_area_from_contacts(
                contacts,
                Position(
                    self.probability_area["center"]["lat"],
                    self.probability_area["center"]["lon"],
                ),
                self.probability_area["radiusM"],
            )
            self.probability_area.update(base)
        elif self.estimate.position:
            self.probability_area["center"] = self.estimate.position.to_dict()
            growth = 18 if self.maneuvered_recently else 8
            self.probability_area["radiusM"] = min(
                9000, self.probability_area["radiusM"] + dt_s * growth
            )
            self.probability_area["confidence"] = max(
                0.0, self.probability_area["confidence"] - 0.01
            )

        useful = [
            point
            for point in self.magnetic_points[-20:]
            if point.get("type") != "false_alarm"
        ]
        if useful:
            total = sum(point.get("confidence", 0.2) for point in useful)
            lat = (
                sum(
                    point["targetCue"]["lat"] * point.get("confidence", 0.2)
                    for point in useful
                )
                / total
            )
            lon = (
                sum(
                    point["targetCue"]["lon"] * point.get("confidence", 0.2)
                    for point in useful
                )
                / total
            )
            self.probability_area["center"] = {"lat": lat, "lon": lon}
            self.probability_area["radiusM"] = max(
                700, self.probability_area["radiusM"] * 0.82
            )
            self.probability_area["confidence"] = min(
                0.98, self.probability_area["confidence"] + 0.06
            )

        center = self.probability_area["center"]
        radius = self.probability_area["radiusM"]
        self.probability_area["heat"] = [
            {
                "center": center,
                "radiusM": radius,
                "weight": round(self.probability_area["confidence"], 3),
            },
            {
                "center": center,
                "radiusM": radius * 0.55,
                "weight": round(
                    min(1.0, self.probability_area["confidence"] + 0.18), 3
                ),
            },
        ]

    def _update_cooperative_mission(
        self, sonar_contacts: List[Dict], new_magnetic_points: List[Dict]
    ) -> None:
        useful_magnetic = [
            point
            for point in new_magnetic_points
            if point.get("type") != "false_alarm"
        ]
        has_new_information = bool(sonar_contacts or useful_magnetic)
        previous_age_s = (
            self.time_s - self.last_target_info_time_s
            if self.last_target_info_time_s >= 0
            else float("inf")
        )
        first_information = self.last_target_info_time_s < 0 and has_new_information
        reacquired = (
            has_new_information
            and previous_age_s
            > self.config["cooperative_search"]["contactFreshnessS"]
        )
        if first_information or reacquired:
            self.suspect_since_s = self.time_s
            self.confirmation_achieved = False
        if has_new_information and self.estimate.position:
            self.last_target_info_time_s = self.time_s
            self.estimate.update_time_s = self.time_s
            self.last_known_target_position = Position(
                self.estimate.position.lat, self.estimate.position.lon
            )
            self.last_known_target_heading_deg = (
                self.estimate.heading_deg
                if self.estimate.heading_deg is not None
                else self.target.heading_deg
            )
            self.last_known_target_speed_mps = (
                self.estimate.speed_mps
                if self.estimate.speed_mps is not None
                else self.target.speed_mps
            )
            if sonar_contacts:
                self.last_detector_id = max(
                    sonar_contacts, key=lambda item: item.get("confidence", 0.0)
                )["platformId"]

        if not self.last_known_target_position:
            return

        aging_time_s = max(0.0, self.time_s - self.last_target_info_time_s)
        search_config = self.config["cooperative_search"]
        fresh = aging_time_s <= search_config["contactFreshnessS"]
        confirmation_elapsed_s = (
            self.time_s - self.suspect_since_s
            if self.suspect_since_s is not None
            else 0.0
        )
        self.confirmation_achieved = self.confirmation_achieved or (
            bool(useful_magnetic)
            or confirmation_elapsed_s >= search_config["confirmationHoldS"]
        )
        confirmation_complete = self.confirmation_achieved
        track_fresh = (
            self.tracker.confirmed
            and fresh
            and confirmation_complete
            and self.estimate.confidence
            >= self.config["tracker"].get("trackConfidence", 0.65)
        )
        lost_after_track = self.was_track_fresh and not track_fresh
        self.escape_area = calculate_escape_area(
            self.last_known_target_position,
            self.last_known_target_heading_deg,
            self.last_known_target_speed_mps,
            aging_time_s,
            search_config,
            self.estimate.confidence,
        )
        self.escape_area["generation"] = self.escape_area_generation
        self.escape_area["lastKnownPosition"] = (
            self.last_known_target_position.to_dict()
        )
        self.probability_area.update(
            {
                "center": self.escape_area["center"],
                "radiusM": self.escape_area["radiusM"],
                "confidence": self.escape_area["confidence"],
            }
        )
        self.probability_area["heat"] = [
            {
                "center": self.escape_area["center"],
                "radiusM": self.escape_area["radiusM"],
                "weight": self.escape_area["confidence"],
            },
            {
                "center": self.escape_area["center"],
                "radiusM": self.escape_area["radiusM"] * 0.5,
                "weight": min(1.0, self.escape_area["confidence"] + 0.2),
            },
        ]

        periodic_replan = (
            not fresh
            and self.time_s - self.last_usv_replan_time_s
            >= search_config["replanIntervalS"]
        )
        if first_information or lost_after_track or periodic_replan:
            self.escape_area_generation += 1
            self.escape_area["generation"] = self.escape_area_generation
            self._prepare_usv_search_routes()

        if track_fresh:
            self.cooperative_mode = "COOPERATIVE_TRACK"
        elif fresh:
            self.cooperative_mode = "COOPERATIVE_CONFIRM"
        else:
            self.cooperative_mode = "ESCAPE_AREA_SEARCH"
        self.was_track_fresh = track_fresh

    def _dispatch_uavs(self) -> None:
        discovered = bool(self.sonar_contact_history)
        current_generation = self.escape_area_generation
        if discovered and not any(
            uav.task_type == "WIDE_AREA_SUPPORT"
            and uav.task_generation == current_generation
            and uav.status not in {"READY_HOME", "CHARGING", "CRASH_USED", "LOST"}
            for uav in self.uavs
        ):
            self._launch_wave(
                "large", "WIDE_AREA_SUPPORT", 1, home_type="shore"
            )
        if discovered and not any(
            uav.task_type == "FORWARD_ESCAPE_SEARCH"
            and uav.task_generation == current_generation
            and uav.status not in {"READY_HOME", "CHARGING", "CRASH_USED", "LOST"}
            for uav in self.uavs
        ):
            self._launch_wave(
                "small", "FORWARD_ESCAPE_SEARCH", 2, home_type="platform"
            )
            self._launch_wave(
                "medium", "FORWARD_ESCAPE_SEARCH", 2, home_type="platform"
            )

        strong = any(
            point.get("type") == "strong_magnetic"
            for point in self.magnetic_points[-20:]
        )
        useful_recent = [
            point
            for point in self.magnetic_points[-12:]
            if point.get("type") != "false_alarm"
        ]
        if (strong or len(useful_recent) >= 2) and not self.fine_sweep_started:
            self.fine_sweep_started = True
            self._launch_wave("medium", "FINE_SWEEP", 2)

        poor_track = (
            self.tracker.confirmed
            and self.estimate.confidence
            < self.config["tracker"].get("trackConfidence", 0.65)
        )
        expanding = (
            self.probability_area["radiusM"]
            > self.config["fusion"].get("reacquireRadiusM", 4200)
        )
        if (
            discovered
            and self.tracker.confirmed
            and (poor_track or expanding or self.maneuvered_recently)
        ):
            if not any(
                uav.task_type == "SUPPLEMENT_SWEEP"
                and uav.status not in {"READY_HOME", "CRASH_USED"}
                for uav in self.uavs
            ):
                self.supplement_started = True
                if not self._launch_wave("small", "SUPPLEMENT_SWEEP", 1):
                    self._launch_wave("medium", "SUPPLEMENT_SWEEP", 1)

    def _assign_confirmed_uav_tracking(self) -> None:
        if not self.estimate.position or self.last_target_info_time_s < 0:
            return
        aging_time_s = self.time_s - self.last_target_info_time_s
        if aging_time_s > self.config["cooperative_search"]["contactFreshnessS"]:
            return
        candidates = [
            uav
            for uav in self.uavs
            if uav.status in {"LAUNCHING", "TRANSIT_TO_AREA", "TASK_SWEEP"}
        ]
        active = [
            uav
            for uav in candidates
            if distance_m(uav.position, self.estimate.position)
            <= max(2500.0, uav.sensor_radius_m * 3.0)
        ]
        if not active and candidates:
            nearest = min(
                candidates,
                key=lambda uav: distance_m(uav.position, self.estimate.position),
            )
            if distance_m(
                nearest.position, self.estimate.position
            ) <= self.config["cooperative_search"]["confirmationResponseRadiusM"]:
                active = [nearest]
        if self.cooperative_mode == "COOPERATIVE_TRACK":
            for uav in [item for item in active if item.home_type == "shore"]:
                if uav.task_type != "TRACK_RELAY":
                    was_launching = uav.status == "LAUNCHING"
                    uav.task_type = "TRACK_RELAY"
                    uav.task_generation = self.escape_area_generation
                    uav.tracking_start_index = None
                    if not was_launching:
                        self._set_uav_state(uav, "TRANSIT_TO_AREA")
                    uav.speed_mps = uav.cruise_speed_mps
                    uav.route = plan_confirmation_route(
                        self.estimate.position,
                        self.estimate.heading_deg or self.target.heading_deg,
                        0,
                        "orbit",
                        self.config["cooperative_search"]["confirmationRadiusM"] * 2,
                    )
                    uav.route_index = 0
            active = [uav for uav in active if uav.home_type != "shore"]
        task_type = (
            "TARGET_TRACK"
            if self.cooperative_mode == "COOPERATIVE_TRACK"
            else "TARGET_CONFIRM"
        )
        for index, uav in enumerate(active):
            refresh_confirmation_route = (
                task_type == "TARGET_CONFIRM"
                and uav.task_type == task_type
                and uav.status == "TRANSIT_TO_AREA"
                and self.time_s - uav.route_planned_time_s >= 120
            )
            if uav.task_type == task_type and not refresh_confirmation_route:
                continue
            was_launching = uav.status == "LAUNCHING"
            uav.task_type = task_type
            uav.task_generation = self.escape_area_generation
            uav.tracking_start_index = None
            if not was_launching:
                uav.status = "TRANSIT_TO_AREA"
                uav.color_status = UAV_COLORS[uav.status]
            uav.speed_mps = uav.cruise_speed_mps
            if task_type == "TARGET_TRACK":
                uav.route = self._tracking_zigzag_route(uav, index, len(active))
            else:
                uav.route = plan_confirmation_route(
                    self.estimate.position,
                    self.estimate.heading_deg or self.target.heading_deg,
                    index,
                    self.config["cooperative_search"]["confirmationPattern"],
                    self.config["cooperative_search"]["confirmationRadiusM"],
                )
            uav.route_index = 0
            uav.route_planned_time_s = self.time_s
        self.zigzag_tracking_started = bool(active)

    def _tracking_zigzag_route(self, uav, index: int, count: int) -> List[Position]:
        heading = self.estimate.heading_deg
        if heading is None:
            heading = self.target.heading_deg
        lane_offset = (index - (count - 1) / 2) * 260.0
        center = destination(
            self.estimate.position,
            (heading + (90 if lane_offset >= 0 else -90)) % 360,
            abs(lane_offset),
        )
        return plan_tracking_zigzag(
            center,
            heading,
            lateral_m=480.0,
            forward_step_m=420.0,
            legs=14,
        )

    def _launch_wave(
        self,
        uav_type: str,
        task_type: str,
        count: int,
        home_type: str | None = None,
    ) -> bool:
        candidates = [
            uav
            for uav in self.uavs
            if uav.uav_type == uav_type
            and uav.status == "READY_HOME"
            and (home_type is None or uav.home_type == home_type)
        ]
        if home_type == "platform":
            grouped = {}
            for uav in candidates:
                grouped.setdefault(uav.parent_id, []).append(uav)
            candidates = [
                group[index]
                for index in range(max((len(group) for group in grouped.values()), default=0))
                for group in grouped.values()
                if index < len(group)
            ]
        launched = 0
        for index, uav in enumerate(candidates[:count]):
            uav.position = self._home_position(uav)
            uav.status = "LAUNCHING"
            uav.color_status = UAV_COLORS[uav.status]
            uav.launched = True
            uav.task_type = task_type
            uav.task_generation = self.escape_area_generation
            uav.state_time_s = 0.0
            uav.route_index = 0
            if not uav.track:
                uav.track = [uav.position]
            elif distance_m(uav.track[-1], uav.position) > 1.0:
                uav.track.append(uav.position)
            uav.route = self._route_for_task(
                uav, task_type, index, max(1, count)
            )
            uav.route_planned_time_s = self.time_s
            launched += 1
        return launched > 0

    def _route_for_task(
        self, uav, task_type: str, index: int, count: int
    ) -> List[Position]:
        sweep = self.config["sweep"]
        if task_type == "FINE_SWEEP":
            radius = sweep["fine_sweep_area_radius_m"]
            spacing = sweep["fine_line_spacing_m"]
        elif task_type == "SUPPLEMENT_SWEEP":
            radius = sweep["supplement_sweep_area_radius_m"]
            spacing = sweep["supplement_line_spacing_m"]
        elif task_type == "WIDE_AREA_SUPPORT":
            radius = sweep["coarse_sweep_area_radius_m"] * 1.25
            spacing = sweep["coarse_line_spacing_m"] * 1.25
        else:
            radius = sweep["coarse_sweep_area_radius_m"]
            spacing = sweep["coarse_line_spacing_m"]
        area = self.escape_area or self.probability_area
        center = Position(area["center"]["lat"], area["center"]["lon"])
        if task_type in {"FORWARD_ESCAPE_SEARCH", "WIDE_AREA_SUPPORT"}:
            heading = area.get(
                "predictedHeadingDeg",
                self.estimate.heading_deg or self.target.heading_deg,
            )
            lead = self.config["cooperative_search"]["uavLeadDistanceM"]
            if task_type == "WIDE_AREA_SUPPORT":
                lead *= 1.4
            center = destination(center, heading, lead)
        approach_heading = bearing_deg(uav.position, center)
        lane_index = index - (count - 1) / 2
        lane_spacing = max(spacing * 2.2, min(1400.0, radius * 0.42))
        lateral_offset = lane_index * lane_spacing
        approach_center = destination(
            center, (approach_heading + 180) % 360, radius * 0.72
        )
        staging = destination(
            approach_center,
            (approach_heading + (90 if lateral_offset >= 0 else -90)) % 360,
            abs(lateral_offset),
        )
        partition_center = destination(
            center,
            (approach_heading + (90 if lateral_offset >= 0 else -90)) % 360,
            abs(lateral_offset),
        )
        sweep_route = plan_sweep(
            {
                "center": partition_center.to_dict(),
                "radiusM": max(700.0, radius * 0.48),
            },
            self.config["sweep"].get("sweep_pattern_type", "parallel_lines"),
            spacing,
            self.config["uav"].get("legs", 7),
        )
        return [staging, *sweep_route]

    def _update_uavs(self, dt_s: float) -> List[Dict]:
        points: List[Dict] = []
        launch_duration = self.config["uav"].get("launch_duration_sec", 20)
        landing_duration = self.config["uav"].get("landing_duration_sec", 30)
        for uav in self.uavs:
            uav.state_time_s += dt_s
            if uav.status == "READY_HOME":
                uav.color_status = UAV_COLORS[uav.status]
                continue
            if uav.status == "CHARGING":
                uav.charging_time_s += dt_s
                uav.battery_ratio = min(
                    1.0, uav.charging_time_s / max(1.0, uav.charge_time_s)
                )
                if uav.charging_time_s >= uav.charge_time_s:
                    self._set_uav_state(uav, "READY_HOME")
                    uav.mission_time_s = 0.0
                    uav.magnetic_time_s = 0.0
                    uav.charging_time_s = 0.0
                    uav.task_type = "NONE"
                continue
            if uav.status in {"CRASH_USED", "LOST"}:
                continue

            uav.mission_time_s += dt_s
            uav.battery_ratio = max(
                0.0, 1.0 - uav.mission_time_s / max(1.0, uav.endurance_s)
            )
            self._update_communication(uav)
            if uav.mission_time_s >= uav.endurance_s:
                if uav.recoverable and distance_m(
                    uav.position, self._home_position(uav)
                ) <= 200:
                    self._set_uav_state(uav, "LANDING")
                else:
                    self._set_uav_state(uav, "CRASH_USED")
                    uav.speed_mps = 0.0
                continue

            if uav.status == "LAUNCHING":
                if uav.state_time_s >= launch_duration:
                    self._set_uav_state(uav, "TRANSIT_TO_AREA")
                    uav.speed_mps = uav.cruise_speed_mps
                continue

            reserve = self._return_reserve_s(uav)
            remaining = uav.endurance_s - uav.mission_time_s
            if uav.recoverable and remaining <= reserve + 90:
                self._set_uav_state(uav, "LOW_ENERGY")

            if uav.status == "LOW_ENERGY":
                self._set_uav_state(uav, "RETURN_HOME")

            if uav.status == "TRANSIT_TO_AREA":
                if not uav.route:
                    self._finish_uav_task(uav)
                    continue
                if self._move_uav_to(uav, uav.route[0], dt_s):
                    self._set_uav_state(uav, "TASK_SWEEP")
                    if uav.task_type in {
                        "TARGET_CONFIRM",
                        "TARGET_TRACK",
                        "TRACK_RELAY",
                    }:
                        uav.tracking_start_index = max(0, len(uav.track) - 1)
                    uav.speed_mps = (
                        uav.cruise_speed_mps
                        if uav.task_type
                        in {"TARGET_CONFIRM", "TARGET_TRACK", "TRACK_RELAY"}
                        else uav.sweep_speed_mps
                    )
                    uav.route_index = 1
                continue

            if uav.status == "TASK_SWEEP":
                uav.magnetic_time_s += dt_s
                anomaly = magnetic_anomaly(
                    uav, self.target, self.config["magnetic"], self.rng
                )
                if anomaly:
                    anomaly["simTimeS"] = round(self.time_s, 1)
                    points.append(anomaly)
                if (
                    uav.task_type
                    not in {"TARGET_CONFIRM", "TARGET_TRACK", "TRACK_RELAY"}
                    and uav.magnetic_time_s >= uav.magnetic_work_s
                ):
                    self._finish_uav_task(uav)
                    continue
                if uav.route_index >= len(uav.route):
                    if (
                        uav.task_type
                        in {"TARGET_CONFIRM", "TARGET_TRACK", "TRACK_RELAY"}
                        and self.estimate.position
                    ):
                        active_tracking = [
                            item
                            for item in self.uavs
                            if item.task_type == uav.task_type
                            and item.status == "TASK_SWEEP"
                        ]
                        index = active_tracking.index(uav)
                        if uav.task_type == "TARGET_TRACK":
                            uav.route = self._tracking_zigzag_route(
                                uav, index, len(active_tracking)
                            )
                        elif uav.task_type == "TRACK_RELAY":
                            uav.route = plan_confirmation_route(
                                self.estimate.position,
                                self.estimate.heading_deg or self.target.heading_deg,
                                index,
                                "orbit",
                                self.config["cooperative_search"][
                                    "confirmationRadiusM"
                                ]
                                * 2,
                            )
                        else:
                            uav.route = plan_confirmation_route(
                                self.estimate.position,
                                self.estimate.heading_deg or self.target.heading_deg,
                                index,
                                self.config["cooperative_search"][
                                    "confirmationPattern"
                                ],
                                self.config["cooperative_search"][
                                    "confirmationRadiusM"
                                ],
                            )
                        uav.route_index = 0
                    else:
                        self._finish_uav_task(uav)
                        continue
                if self._move_uav_to(uav, uav.route[uav.route_index], dt_s):
                    uav.route_index += 1
                continue

            if uav.status == "RETURN_HOME":
                uav.speed_mps = uav.cruise_speed_mps
                if self._move_uav_to(uav, self._home_position(uav), dt_s):
                    self._set_uav_state(uav, "LANDING")
                    uav.speed_mps = 0.0
                continue

            if uav.status == "LANDING" and uav.state_time_s >= landing_duration:
                self._set_uav_state(uav, "CHARGING")
                uav.launched = True
                uav.charging_time_s = 0.0
                uav.battery_ratio = 0.0

        return points

    def _move_uav_to(self, uav, target: Position, dt_s: float) -> bool:
        distance = distance_m(uav.position, target)
        if distance <= max(50.0, uav.speed_mps * dt_s):
            uav.position = target
            uav.track.append(uav.position)
            return True
        uav.heading_deg = bearing_deg(uav.position, target)
        move_platform(uav, dt_s)
        return False

    def _finish_uav_task(self, uav) -> None:
        if uav.task_type == "FORWARD_ESCAPE_SEARCH":
            self.coarse_sweep_completed = True
        if uav.recoverable:
            self._set_uav_state(uav, "RETURN_HOME")
        else:
            self._set_uav_state(uav, "CRASH_USED")
            uav.speed_mps = 0.0

    def _set_uav_state(self, uav, status: str) -> None:
        uav.status = status
        uav.state_time_s = 0.0
        uav.color_status = UAV_COLORS[status]
        uav.launched = status != "READY_HOME"

    def _return_reserve_s(self, uav) -> float:
        return distance_m(uav.position, self._home_position(uav)) / max(
            1.0, uav.cruise_speed_mps
        )

    def _update_communication(self, uav) -> None:
        distance = distance_m(uav.position, self._home_position(uav))
        uav.communication_status = (
            "CONNECTED" if distance <= uav.communication_range_m else "DEGRADED"
        )

    def _update_tracking_quality(self, dt_s: float) -> None:
        threshold = self.config["tracker"].get("trackConfidence", 0.65)
        contact_age = (
            self.time_s - self.last_target_info_time_s
            if self.last_target_info_time_s >= 0
            else float("inf")
        )
        if (
            self.estimate.confidence >= threshold
            and contact_age
            <= self.config["cooperative_search"]["contactFreshnessS"]
        ):
            self.lost_tracking_s = 0.0
        else:
            self.lost_tracking_s += dt_s

    def _current_step_s(self, base_dt_s: float) -> float:
        if self._uavs_active():
            return max(1.0, base_dt_s / 2.0)
        return base_dt_s

    def _uavs_active(self) -> bool:
        active_states = {
            "LAUNCHING",
            "TRANSIT_TO_AREA",
            "TASK_SWEEP",
            "RETURN_HOME",
            "LANDING",
            "LOW_ENERGY",
        }
        return any(uav.status in active_states for uav in self.uavs)

    def _update_attack(self, dt_s: float) -> None:
        if self.missile and self.missile["active"]:
            flight_s = self.config["tracker"].get("missileFlightS", 200)
            self.missile["progress"] = min(
                1.0, self.missile["progress"] + dt_s / flight_s
            )
            if self.missile["progress"] >= 1.0:
                self.missile["active"] = False
                self.missile["impact"] = True
                self.tracker.strike_success = self._strike_hit()
            return
        if self.cooperative_mode != "COOPERATIVE_TRACK":
            return
        estimate_distance = (
            distance_m(self.attack_boat.position, self.estimate.position)
            if self.estimate.position
            else float("inf")
        )
        close_fire_control = (
            bool(self.sonar_contact_history)
            and self.estimate.position is not None
            and self.estimate.confidence >= 0.45
            and estimate_distance <= self.attack_boat.attack_range_m
        )
        if close_fire_control:
            self.tracker.attack_solution = True
        if (
            not self.tracker.attack_solution
            or self.tracker.missile_launched
            or not self.estimate.position
        ):
            return
        if estimate_distance <= self.attack_boat.attack_range_m:
            self.tracker.missile_launched = True
            self.missile = {
                "active": True,
                "impact": False,
                "from": self.attack_boat.position.to_dict(),
                "to": self.estimate.position.to_dict(),
                "progress": 0.0,
                "result": "pending",
                "launchConfidence": round(self.estimate.confidence, 3),
                "launchErrorM": round(self.estimate.error_m or 999999, 1),
                "launchTruthDistanceM": round(
                    distance_m(self.attack_boat.position, self.target.position), 1
                ),
            }

    def _strike_hit(self) -> bool:
        hit = (
            self.missile["launchTruthDistanceM"]
            <= self.attack_boat.attack_range_m * 1.25
            and self.missile["launchErrorM"]
            <= self.config["tracker"].get("successErrorM", 500)
            and self.missile["launchConfidence"]
            >= self.config["tracker"].get("successConfidence", 0.85)
        )
        self.missile["result"] = "hit" if hit else "miss"
        return hit

    def _update_inventory(self) -> None:
        for boat in [*self.detect_boats, self.attack_boat]:
            assigned = [uav for uav in self.uavs if uav.parent_id == boat.id]
            boat.uav_inventory_summary = {
                "total": len(assigned),
                "small": sum(uav.uav_type == "small" for uav in assigned),
                "medium": sum(uav.uav_type == "medium" for uav in assigned),
                "ready": sum(uav.status == "READY_HOME" for uav in assigned),
                "active": sum(
                    uav.status
                    not in {"READY_HOME", "CHARGING", "CRASH_USED", "LOST"}
                    for uav in assigned
                ),
                "charging": sum(uav.status == "CHARGING" for uav in assigned),
                "crashUsed": sum(uav.status == "CRASH_USED" for uav in assigned),
            }

    def _evaluate_outcome(self) -> None:
        if self.missile and self.missile.get("impact"):
            if self.missile.get("result") == "hit":
                self.mission_outcome = "SUCCESS"
            else:
                self.mission_outcome = "FAILURE"
                self.failure_reason = "攻击未命中目标"
            return
        if not in_bounds(self.target.position, self.config["area"]["bounds"]):
            self.mission_outcome = "FAILURE"
            self.failure_reason = "目标潜艇逃离封控海域"
        elif self.time_s >= self.config["mission"]["max_mission_time_sec"]:
            if self.evaluator.success:
                self.mission_outcome = "SUCCESS"
            else:
                self.mission_outcome = "FAILURE"
                self.failure_reason = "达到最大任务时间且未满足任务成功条件"

    def _record_series(self) -> None:
        if self.estimate.position:
            self.estimate_track.append(
                {"timeS": round(self.time_s, 1), **self.estimate.position.to_dict()}
            )
            self.estimate_track = self.estimate_track[-180:]
        self.confidence_history.append(
            {
                "timeS": round(self.time_s, 1),
                "confidence": round(self.estimate.confidence, 3),
            }
        )
        self.confidence_history = self.confidence_history[-180:]

    def _task_phase(self) -> str:
        if self.mission_outcome != "RUNNING" or (
            self.missile and self.missile.get("impact")
        ):
            return "ASSESSMENT"
        if (
            self.tracker.attack_solution
            and self.cooperative_mode == "COOPERATIVE_TRACK"
        ):
            return "ATTACK_SOLUTION"
        if self.cooperative_mode == "COOPERATIVE_TRACK":
            return "CONTINUOUS_COOPERATIVE_TRACK"
        if self.cooperative_mode == "COOPERATIVE_CONFIRM":
            return "SUSPECT_CONFIRMATION"
        if (
            self.cooperative_mode == "ESCAPE_AREA_SEARCH"
            and self.escape_area_generation > 1
        ):
            return "LOST_CONTACT_REPLAN_SEARCH"
        if self.cooperative_mode == "ESCAPE_AREA_SEARCH":
            return "ESCAPE_AREA_SWEEP"
        if self.supplement_started and self.lost_tracking_s > 0:
            return "SUPPLEMENT_SWEEP"
        if self.estimate.source == "sonar+magnetic":
            return "ACOUSTIC_MAGNETIC_FUSION"
        if self.fine_sweep_started:
            return "FINE_SWEEP"
        if self.magnetic_points:
            return "MAGNETIC_ANOMALY_UPDATE"
        if any(uav.task_type == "FORWARD_ESCAPE_SEARCH" for uav in self.uavs):
            return "AIR_FIRST_FORWARD_SEARCH"
        if self.sonar_contact_history and self.probability_area:
            return "PROBABILITY_AREA_GENERATION"
        if self.last_sonar_contacts:
            return "SONAR_CONTACT"
        if self.time_s <= 40:
            return "BARRIER_DEPLOYMENT"
        return "BARRIER_SEARCH"

    def snapshot(self) -> Dict:
        metrics = self.evaluator.snapshot()
        metrics["missionOutcome"] = self.mission_outcome
        metrics["failureReason"] = self.failure_reason or metrics["failureReason"]
        return {
            "simulationId": self.id,
            "timeS": round(self.time_s, 1),
            "phase": self.phase,
            "missionOutcome": self.mission_outcome,
            "currentStepS": round(
                self._current_step_s(
                    self.config["simulation"].get("stepS", 20)
                ),
                2,
            ),
            "targetConfirmed": (
                self.tracker.confirmed
                and self.cooperative_mode == "COOPERATIVE_TRACK"
            ),
            "attackSolutionReady": (
                self.tracker.attack_solution
                and self.cooperative_mode == "COOPERATIVE_TRACK"
            ),
            "detectBoat": self.detect_boat.sonar_snapshot(),
            "detectBoats": [boat.sonar_snapshot() for boat in self.detect_boats],
            "attackBoat": self.attack_boat.sonar_snapshot(),
            "uavs": [uav.snapshot() for uav in self.uavs],
            "submarineTruth": self.target.snapshot(),
            "targetTruth": self.target.snapshot(),
            "submarineEstimate": self.estimate.snapshot(),
            "targetEstimate": self.estimate.snapshot(),
            "sonarContacts": self.last_sonar_contacts,
            "sonarContactHistory": self.sonar_contact_history[-80:],
            "magneticAnomalies": self.magnetic_points[-100:],
            "probabilityArea": self.probability_area,
            "escapeArea": self.escape_area,
            "cooperativeMode": self.cooperative_mode,
            "confirmationAchieved": self.confirmation_achieved,
            "escapeAreaGeneration": self.escape_area_generation,
            "targetInformationAgeS": (
                round(self.time_s - self.last_target_info_time_s, 1)
                if self.last_target_info_time_s >= 0
                else None
            ),
            "usvSearchAssignments": {
                boat_id: {
                    "route": [point.to_dict() for point in route],
                    "routeIndex": self.usv_route_indices.get(boat_id, 0),
                }
                for boat_id, route in self.usv_search_routes.items()
            },
            "estimateTrack": self.estimate_track[-120:],
            "confidenceHistory": self.confidence_history[-120:],
            "lostTrackingS": round(self.lost_tracking_s, 1),
            "missile": self.missile,
            "metrics": metrics,
            "params": {
                "runtimeSeed": self.config["runtimeSeed"],
                "scenario": self.config.get("scenario", {}),
                "area": self.config["area"],
                "tracker": self.config.get("tracker", {}),
                "uav": self.config.get("uav", {}),
                "cooperativeSearch": self.config.get("cooperative_search", {}),
                "simulation": self.config.get("simulation", {}),
            },
        }
