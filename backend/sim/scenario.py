import json
import random
from copy import deepcopy
from pathlib import Path
from typing import Dict, Tuple

from backend.sim.entities import Position, SonarPlatform, Submarine, UAV, knots_to_mps
from backend.sim.motion import destination, distance_m

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCENARIO = ROOT / "scenarios" / "scenario.json"
TEMPLATE_DIR = ROOT / "scenarios" / "templates"
SCENARIO_TEMPLATES = {
    "strait_blockade": {
        "name": "海峡封控巡逻",
        "description": "三艇分段巡逻，发现后主跟踪与左右夹持，确潜后攻潜艇前出。",
        "path": TEMPLATE_DIR / "strait_blockade.json",
    },
    "breakthrough_encirclement": {
        "name": "目标突防围捕",
        "description": "目标近线突防，强调半包围、补测、跟踪修正和攻击解生成。",
        "path": TEMPLATE_DIR / "breakthrough_encirclement.json",
    },
}


def list_scenario_templates() -> list[Dict]:
    return [
        {"id": template_id, "name": item["name"], "description": item["description"]}
        for template_id, item in SCENARIO_TEMPLATES.items()
    ]


def load_scenario(
    path: Path = DEFAULT_SCENARIO, template_id: str | None = None
) -> Dict:
    with path.open("r", encoding="utf-8") as fp:
        config = json.load(fp)
    if template_id:
        template = SCENARIO_TEMPLATES.get(template_id)
        if template is None:
            template_id = "strait_blockade"
            template = SCENARIO_TEMPLATES[template_id]
        with template["path"].open("r", encoding="utf-8") as fp:
            config = _deep_merge(config, json.load(fp))
    return _normalize_config(config)


def build_initial_state(config: Dict) -> Tuple[list[SonarPlatform], SonarPlatform, Submarine, list[UAV]]:
    rng = random.Random(config.get("runtimeSeed", config.get("seed", 20260611)))
    detect_cfg = config["detect_usv"]
    attack_cfg = config["attack_usv"]
    sub_cfg = config["submarine"]

    target = Submarine(
        id="submarine",
        name="敌方潜艇",
        kind="submarine",
        position=_initial_position(sub_cfg, config["area"], rng),
        heading_deg=_random_heading(sub_cfg["heading_deg"], rng),
        speed_mps=rng.uniform(*sub_cfg["speed_mps"]),
        status="NORMAL_TRANSIT",
        stealth=sub_cfg.get("stealth", 0.66),
    )
    target.track.append(target.position)

    fine_sonar = config["sonar"]["fine_towed_array"]
    detect_boats = []
    for index in range(int(detect_cfg.get("count", 2))):
        position = (
            normalized_to_geodetic(
                detect_cfg["initial_positions_normalized"][index], config["area"]
            )
            if detect_cfg.get("initial_positions_normalized")
            else _meters_to_geodetic(
                detect_cfg["initial_positions_m"][index], config["area"]
            )
            if config.get("coordinate_mode") == "geodetic"
            and detect_cfg.get("initial_positions_m")
            else _position_away_from(
                target.position,
                config["area"]["bounds"],
                detect_cfg.get("initial_distance_m", [23000, 30000]),
                rng,
                occupied=[boat.position for boat in detect_boats],
            )
        )
        detect_boat = SonarPlatform(
            id=f"detect_boat_{index + 1}",
            name=f"探潜艇{index + 1}",
            kind="detect_boat",
            position=position,
            heading_deg=rng.uniform(70, 110),
            speed_mps=knots_to_mps(detect_cfg["sonar_speed_kn"]),
            status=(
                "LINE_SONAR_PATROL"
                if detect_cfg.get("patrol_segments_m")
                else "DEPLOY_TO_BLOCKADE"
            ),
            sonar_range_m=fine_sonar["max_detection_range_m"],
            sonar_effective_range_m=fine_sonar["effective_detection_range_m"],
            sonar_stable_range_m=fine_sonar["stable_tracking_range_m"],
            sonar_accuracy_m=fine_sonar["range_error_m"],
            sonar_type="fine_towed_array",
            sonar_label="细线阵声纳",
            attack_range_m=0.0,
            default_speed_mps=knots_to_mps(detect_cfg["default_speed_kn"]),
            sonar_speed_mps=knots_to_mps(detect_cfg["sonar_speed_kn"]),
            max_speed_mps=knots_to_mps(detect_cfg["max_speed_kn"]),
        )
        detect_boat.track.append(detect_boat.position)
        detect_boats.append(detect_boat)

    coarse_sonar = config["sonar"]["coarse_towed_array"]
    attack_position = (
        normalized_to_geodetic(
            attack_cfg["initial_position_normalized"], config["area"]
        )
        if attack_cfg.get("initial_position_normalized")
        else _meters_to_geodetic(attack_cfg["initial_position_m"], config["area"])
        if config.get("coordinate_mode") == "geodetic"
        and attack_cfg.get("initial_position_m")
        else _position_away_from(
            target.position,
            config["area"]["bounds"],
            attack_cfg.get("initial_distance_m", [18000, 26000]),
            rng,
            occupied=[boat.position for boat in detect_boats],
        )
    )
    attack_boat = SonarPlatform(
        id="attack_boat",
        name="攻潜艇",
        kind="attack_boat",
        position=attack_position,
        heading_deg=180.0,
        speed_mps=0.0,
        status=(
            "AREA_STANDBY"
            if attack_cfg.get("standby_area_m")
            else "STANDBY_REAR"
        ),
        sonar_range_m=coarse_sonar["max_detection_range_m"],
        sonar_effective_range_m=coarse_sonar["effective_detection_range_m"],
        sonar_stable_range_m=coarse_sonar.get("stable_tracking_range_m", 10000),
        sonar_accuracy_m=coarse_sonar["range_error_m"],
        sonar_type="coarse_towed_array",
        sonar_label="粗线阵声纳",
        attack_range_m=config["attack_solution"]["attack_solution_range_m"],
        default_speed_mps=knots_to_mps(attack_cfg["default_speed_kn"]),
        sonar_speed_mps=knots_to_mps(attack_cfg["sonar_speed_kn"]),
        max_speed_mps=knots_to_mps(attack_cfg["max_speed_kn"]),
    )
    attack_boat.track.append(attack_boat.position)
    return detect_boats, attack_boat, target, _build_uavs(config, detect_boats, attack_boat)


def clamp_to_bounds(position: Position, bounds: Dict) -> Position:
    return Position(
        min(max(position.lat, bounds["south"]), bounds["north"]),
        min(max(position.lon, bounds["west"]), bounds["east"]),
    )


def in_bounds(position: Position, bounds: Dict) -> bool:
    return (
        bounds["south"] <= position.lat <= bounds["north"]
        and bounds["west"] <= position.lon <= bounds["east"]
    )


def _random_position(config: Dict, rng: random.Random) -> Position:
    if "lat_range" in config and "lon_range" in config:
        return Position(lat=rng.uniform(*config["lat_range"]), lon=rng.uniform(*config["lon_range"]))
    x_range = config.get("x_range_m", config.get("x_range"))
    y_range = config.get("y_range_m", config.get("y_range"))
    return Position(lat=rng.uniform(*y_range), lon=rng.uniform(*x_range))


def _initial_position(config: Dict, area: Dict, rng: random.Random) -> Position:
    if config.get("initial_position_normalized"):
        return normalized_to_geodetic(config["initial_position_normalized"], area)
    if config.get("initial_position_m"):
        return _meters_to_geodetic(config["initial_position_m"], area)
    if config.get("x_range_m") and config.get("y_range_m"):
        return meters_to_geodetic(
            [rng.uniform(*config["x_range_m"]), rng.uniform(*config["y_range_m"])],
            area,
        )
    return _random_position(config, rng)


def _random_heading(range_deg: list[float], rng: random.Random) -> float:
    low, high = range_deg
    if low <= high:
        return rng.uniform(low, high)
    return rng.uniform(low, high + 360) % 360


def meters_to_geodetic(xy: list[float], area: Dict) -> Position:
    x, y = xy
    bounds = area["bounds"]
    width = area.get("width_km", 80) * 1000
    height = area.get("height_km", 80) * 1000
    lat = bounds["south"] + (bounds["north"] - bounds["south"]) * y / height
    lon = bounds["west"] + (bounds["east"] - bounds["west"]) * x / width
    return Position(lat, lon)


def geodetic_to_meters(position: Position, area: Dict) -> tuple[float, float]:
    bounds = area["bounds"]
    width = area.get("width_km", 80) * 1000
    height = area.get("height_km", 80) * 1000
    x = (position.lon - bounds["west"]) / (bounds["east"] - bounds["west"]) * width
    y = (position.lat - bounds["south"]) / (bounds["north"] - bounds["south"]) * height
    return x, y


_meters_to_geodetic = meters_to_geodetic


def normalized_to_geodetic(xy: list[float], area: Dict) -> Position:
    x, y = xy
    if not (-1 <= x <= 1 and -1 <= y <= 1):
        raise ValueError("Normalized platform coordinates must be within [-1, 1].")
    bounds = area["bounds"]
    lat = bounds["south"] + (bounds["north"] - bounds["south"]) * (y + 1) / 2
    lon = bounds["west"] + (bounds["east"] - bounds["west"]) * (x + 1) / 2
    return Position(lat, lon)


def _position_away_from(
    center: Position,
    bounds: Dict,
    distance_range_m: list[float],
    rng: random.Random,
    occupied: list[Position] | None = None,
) -> Position:
    occupied = occupied or []
    for _ in range(120):
        candidate = destination(center, rng.uniform(0, 360), rng.uniform(*distance_range_m))
        if not in_bounds(candidate, bounds):
            continue
        if any(distance_m(candidate, other) < 5500 for other in occupied):
            continue
        return candidate
    return clamp_to_bounds(destination(center, rng.uniform(0, 360), distance_range_m[0]), bounds)


def _build_uavs(config: Dict, detect_boats: list[SonarPlatform], attack_boat: SonarPlatform) -> list[UAV]:
    uav_config = config["uav"]
    types = uav_config.get("types", {})
    uavs = []
    loadouts = uav_config.get("platform_loadouts", {})
    parent_specs = []
    for index, boat in enumerate(detect_boats):
        loadout = loadouts.get(
            boat.id,
            {"type": "medium" if index == 0 else "small", "count": 0},
        )
        parent_specs.append(
            (boat, loadout.get("count", 3), index + 1, loadout.get("type", "small"), "platform")
        )
    attack_loadout = loadouts.get(
        attack_boat.id, {"type": "small", "count": 1}
    )
    parent_specs.append(
        (
            attack_boat,
            attack_loadout.get("count", 3),
            4,
            attack_loadout.get("type", "small"),
            "platform",
        )
    )
    shore_xy = uav_config.get("shore_base_position", [3000, 70000])
    shore = (
        meters_to_geodetic(shore_xy, config["area"])
        if config.get("coordinate_mode") == "geodetic"
        else Position(shore_xy[1], shore_xy[0])
    )
    parent_specs.append(
        (None, uav_config.get("shore_support_count", 1), 5, "large", "shore")
    )

    for parent, count, parent_number, uav_type, home_type in parent_specs:
        type_config = types[uav_type]
        for index in range(max(0, int(count))):
            home_position = parent.position if parent else shore
            uav = UAV(
                id=f"{parent.id if parent else 'shore'}_uav_{index + 1}",
                name=(
                    f"岸基无人机{index + 1}"
                    if home_type == "shore"
                    else f"无人机{parent_number}-{index + 1}"
                ),
                kind="uav",
                position=Position(home_position.lat, home_position.lon),
                heading_deg=parent.heading_deg if parent else 90.0,
                speed_mps=0.0,
                status="READY_HOME",
                parent_id=parent.id if parent else None,
                home_type=home_type,
                recoverable=type_config["recoverable"],
                uav_type=uav_type,
                uav_type_label=type_config["label"],
                sensor_radius_m=type_config["sensor_radius_m"],
                strong_anomaly_radius_m=type_config.get("strong_anomaly_radius_m", 250),
                cruise_speed_mps=type_config["cruise_speed_mps"],
                sweep_speed_mps=type_config["sweep_speed_mps"],
                altitude_m=type_config["altitude_m"],
                endurance_s=type_config["max_flight_time_sec"],
                magnetic_work_s=type_config["max_magnetic_work_time_sec"],
                communication_range_m=type_config["communication_range_m"],
                charge_time_s=type_config.get("charge_time_sec", 0),
            )
            uav.track.append(uav.position)
            uavs.append(uav)
    return uavs


def _normalize_config(config: Dict) -> Dict:
    area = config["area"]
    if "bounds" not in area:
        area["center"] = {"lat": area["height_m"] / 2, "lon": area["width_m"] / 2}
        area["bounds"] = {
            "south": 0,
            "west": 0,
            "north": area["height_m"],
            "east": area["width_m"],
        }

    config.setdefault("simulation", {})
    config["simulation"].setdefault("stepS", 40)
    config["simulation"].setdefault("maxTimeS", config["mission"]["max_mission_time_sec"])
    config["simulation"].setdefault("pushIntervalS", 0.18)
    config["simulation"].setdefault("fastPushIntervalS", 0.01)
    config["simulation"].setdefault("attackPushIntervalS", 0.35)
    config["simulation"].setdefault("uavPushIntervalS", 0.06)
    config["simulation"].setdefault("realtime", False)

    config.setdefault("fusion", {})
    config["fusion"]["initialProbabilityRadiusM"] = config["fusion"].get(
        "initial_probability_area_radius_m",
        config["fusion"].get("initialProbabilityRadiusM", 4800),
    )
    config["fusion"]["confirmedProbabilityAreaRadiusM"] = config["fusion"].get(
        "confirmed_probability_area_radius_m",
        config["fusion"].get("confirmedProbabilityAreaRadiusM", 800),
    )
    config["fusion"].setdefault("reacquireRadiusM", 3600)

    config.setdefault("tracker", {})
    config["tracker"].update(
        {
            "confirmConfidence": config.get("fusion", {}).get("confirmation_confidence_threshold", 0.8),
            "trackConfidence": config.get("fusion", {}).get("tracking_confidence_threshold", 0.65),
            "attackConfidence": config["fusion"].get(
                "attack_solution_confidence_threshold",
                config["attack_solution"]["attack_confidence_threshold"],
            ),
            "attackErrorM": config["fusion"].get(
                "max_position_error_for_attack_m",
                config["attack_solution"]["max_position_error_for_attack_m"],
            ),
            "attackRangeM": config["attack_solution"]["attack_solution_range_m"],
            "successErrorM": config["attack_solution"]["max_position_error_for_attack_m"],
            "successConfidence": config["attack_solution"]["attack_confidence_threshold"],
            "successTrackHoldRate": 0.08,
            "minTrackTimeS": config["mission"]["required_tracking_time_sec"],
            "missileFlightS": 200,
        }
    )

    config["uav"].setdefault("legs", 7)
    config.setdefault("cooperative_search", {})
    cooperative = config["cooperative_search"]
    cooperative.setdefault("baseRadiusM", 1200)
    cooperative.setdefault("maxRadiusM", 12000)
    cooperative.setdefault("minimumEscapeSpeedMps", 2.5)
    cooperative.setdefault("maneuverGrowthMps", 2.0)
    cooperative.setdefault("predictionFactor", 0.75)
    cooperative.setdefault("confidencePenaltyM", 1800)
    cooperative.setdefault("confidenceHalfLifeS", 300)
    cooperative.setdefault("contactFreshnessS", 120)
    cooperative.setdefault("replanIntervalS", 240)
    cooperative.setdefault("usvLineSpacingM", 900)
    cooperative.setdefault("usvSeparationM", 1800)
    cooperative.setdefault("minimumUsvSeparationM", 900)
    cooperative.setdefault("arrivalToleranceM", 450)
    cooperative.setdefault("uavLeadDistanceM", 2500)
    cooperative.setdefault("confirmationPattern", "expanding_square")
    cooperative.setdefault("confirmationRadiusM", 900)
    cooperative.setdefault("confirmationResponseRadiusM", 45000)
    cooperative.setdefault("confirmationHoldS", 1500)

    for key in ("detect_usv", "attack_usv", "submarine"):
        platform = config[key]
        if "speed_kn" in platform:
            platform["speed_mps"] = [knots_to_mps(value) for value in platform["speed_kn"]]
        if "max_speed_kn" in platform:
            platform["max_speed_mps"] = knots_to_mps(platform["max_speed_kn"])
    return config


def _deep_merge(base: Dict, override: Dict) -> Dict:
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result
