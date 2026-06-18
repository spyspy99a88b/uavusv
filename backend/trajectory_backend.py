"""Standalone normalized-coordinate ASW trajectory simulation and SVG exporter.

This module is deliberately independent from FastAPI and the frontend. It models
two search vessels, one attack vessel, six UAVs, a randomly evading submarine,
sensor contacts, and an age-growing suspected area.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "scenarios" / "backend_2detect_1attack_6uav.json"
DEFAULT_OUTPUT_DIR = ROOT / "data" / "trajectory_backend"


@dataclass
class Point:
    x: float
    y: float

    def as_list(self) -> List[float]:
        return [round(self.x, 6), round(self.y, 6)]


@dataclass
class Mobile:
    id: str
    name: str
    position: Point
    speed: float
    route: List[Point] = field(default_factory=list)
    route_index: int = 0
    track: List[Point] = field(default_factory=list)
    route_phase_ends: Dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.track.append(Point(self.position.x, self.position.y))

    def move_route(self, dt_s: float) -> None:
        if not self.route:
            return
        target = self.route[self.route_index]
        if move_toward(self, target, dt_s):
            self.route_index = (self.route_index + 1) % len(self.route)


@dataclass
class Contact:
    time_s: float
    source_id: str
    source_name: str
    estimate: Point
    true_position: Point
    distance: float

    def as_dict(self) -> Dict:
        return {
            "time_s": round(self.time_s, 1),
            "source_id": self.source_id,
            "source_name": self.source_name,
            "estimate": self.estimate.as_list(),
            "true_position": self.true_position.as_list(),
            "distance": round(self.distance, 6),
        }


def distance(a: Point, b: Point) -> float:
    return math.hypot(b.x - a.x, b.y - a.y)


def move_toward(mobile: Mobile, target: Point, dt_s: float) -> bool:
    dx = target.x - mobile.position.x
    dy = target.y - mobile.position.y
    remaining = math.hypot(dx, dy)
    step = mobile.speed * dt_s
    if remaining <= step or remaining == 0:
        mobile.position = Point(target.x, target.y)
        mobile.track.append(mobile.position)
        return True
    ratio = step / remaining
    mobile.position = Point(
        mobile.position.x + dx * ratio,
        mobile.position.y + dy * ratio,
    )
    mobile.track.append(mobile.position)
    return False


def zigzag_route(
    x_min: float,
    x_max: float,
    y_low: float,
    y_high: float,
    columns: int,
    start_high: bool,
) -> List[Point]:
    """Create an advancing Z-shaped route with alternating upper/lower vertices."""
    result = []
    for index in range(max(2, columns)):
        x = x_min + (x_max - x_min) * index / max(1, columns - 1)
        high = (index % 2 == 0) == start_high
        result.append(Point(x, y_high if high else y_low))
    # Reverse without duplicating endpoints, making the route continuously reusable.
    return result + list(reversed(result[1:-1]))


def uav_transit_and_sweep_route(
    parent: Point,
    ingress_start_x: float,
    ingress_end_x: float,
    lane_center_y: float,
    x_max: float,
    lane_half_width: float,
    columns: int,
    start_high: bool,
) -> Tuple[List[Point], Dict[str, int]]:
    """Deploy to a lane, fly a parallel ingress leg, then begin zigzag sweeping."""
    formation_point = Point(ingress_start_x, lane_center_y)
    ingress_end = Point(ingress_end_x, lane_center_y)
    sweep = zigzag_route(
        ingress_end_x,
        x_max,
        lane_center_y - lane_half_width,
        lane_center_y + lane_half_width,
        columns,
        start_high,
    )
    route = [formation_point, ingress_end, *sweep]
    return route, {
        "formation_end_route_index": 0,
        "parallel_transit_end_route_index": 1,
        "zigzag_start_route_index": 2,
    }


def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


class TrajectorySimulation:
    def __init__(self, config: Dict):
        self.config = config
        self.rng = random.Random(config["seed"])
        initial = config["initial_positions"]
        detect_initial = config["detect_initial_random"]
        speeds = config["speeds_per_s"]
        search = config["search"]

        self.submarine = Mobile(
            "submarine",
            "敌方潜艇",
            Point(*initial["submarine"]),
            speeds["submarine"],
        )
        detect_x_low, detect_x_high = detect_initial["x_range"]
        self.detect_vessels = [
            Mobile(
                "detect_1",
                "探潜艇1",
                Point(
                    self.rng.uniform(detect_x_low, detect_x_high),
                    detect_initial["detect_1_y"],
                ),
                speeds["detect"],
            ),
            Mobile(
                "detect_2",
                "探潜艇2",
                Point(
                    self.rng.uniform(detect_x_low, detect_x_high),
                    detect_initial["detect_2_y"],
                ),
                speeds["detect"],
            ),
        ]
        self.attack = Mobile(
            "attack",
            "攻潜艇",
            Point(*initial["attack"]),
            speeds["attack"],
        )

        for vessel in self.detect_vessels:
            vessel.route = [
                Point(search["detect_patrol_x_max"], vessel.position.y),
                Point(search["detect_patrol_x_min"], vessel.position.y),
            ]
            vessel.route_phase_ends = {"horizontal_patrol_end_track_index": -1}

        self.uavs: List[Mobile] = []
        uav_y_min = search["uav_target_y_min"]
        uav_y_max = search["uav_target_y_max"]
        lane_spacing = (uav_y_max - uav_y_min) / 6
        for group_index, parent in enumerate(self.detect_vessels, start=1):
            for lane_index in range(3):
                global_lane_index = (group_index - 1) * 3 + lane_index
                lane_center = uav_y_min + lane_spacing * (global_lane_index + 0.5)
                half_width = min(
                    search["uav_lane_half_width"],
                    lane_spacing * 0.42,
                )
                uav = Mobile(
                    f"uav_{group_index}_{lane_index + 1}",
                    f"无人机{group_index}-{lane_index + 1}",
                    Point(parent.position.x, parent.position.y),
                    speeds["uav"],
                )
                uav.route, uav.route_phase_ends = uav_transit_and_sweep_route(
                    parent.position,
                    search["uav_ingress_start_x"],
                    search["uav_ingress_end_x"],
                    lane_center,
                    search["x_max"],
                    half_width,
                    search["uav_zigzag_columns"],
                    (group_index + lane_index) % 2 == 0,
                )
                self.uavs.append(uav)

        evasion = config["submarine_evasion"]
        self.sub_heading = math.radians(evasion["initial_heading_deg"])
        self.next_turn_s = self.rng.uniform(*evasion["turn_interval_s"])
        self.contacts: List[Contact] = []
        self.last_contact: Optional[Contact] = None
        self.detect_zigzag_started = False
        self.detect_zigzag_start_s: Optional[float] = None
        self.attack_started = False
        self.attack_start_s: Optional[float] = None
        self.suspected_history: List[Dict] = []
        self.time_s = 0.0

    def run(self) -> Dict:
        duration = float(self.config["duration_s"])
        dt_s = float(self.config["step_s"])
        next_area_record_s = 0.0
        while self.time_s < duration:
            self.time_s = min(duration, self.time_s + dt_s)
            self._move_submarine(dt_s)
            for vessel in self.detect_vessels:
                vessel.move_route(dt_s)
            for uav in self.uavs:
                uav.move_route(dt_s)
            self._move_attack(dt_s)
            self._detect()
            if self.time_s >= next_area_record_s:
                self.suspected_history.append(self._suspected_area())
                next_area_record_s += 300
        if not self.suspected_history or self.suspected_history[-1]["time_s"] != self.time_s:
            self.suspected_history.append(self._suspected_area())
        return self.result()

    def _move_submarine(self, dt_s: float) -> None:
        evasion = self.config["submarine_evasion"]
        if self.time_s >= self.next_turn_s:
            turn = math.radians(self.rng.uniform(-evasion["max_turn_deg"], evasion["max_turn_deg"]))
            self.sub_heading += turn
            self.next_turn_s = self.time_s + self.rng.uniform(*evasion["turn_interval_s"])

        breakthrough_target = Point(*evasion["breakthrough_target"])
        desired_heading = math.atan2(
            breakthrough_target.y - self.submarine.position.y,
            breakthrough_target.x - self.submarine.position.x,
        )
        heading_error = math.atan2(
            math.sin(desired_heading - self.sub_heading),
            math.cos(desired_heading - self.sub_heading),
        )
        self.sub_heading += heading_error * evasion.get("breakthrough_steering", 0.12)

        bounds = self.config["coordinate_bounds"]
        margin = evasion["boundary_margin"]
        low, high = bounds[0] + margin, bounds[1] - margin
        predicted = Point(
            self.submarine.position.x + math.cos(self.sub_heading) * self.submarine.speed * dt_s,
            self.submarine.position.y + math.sin(self.sub_heading) * self.submarine.speed * dt_s,
        )
        if predicted.x < low or predicted.x > high:
            self.sub_heading = math.pi - self.sub_heading
        if predicted.y < low or predicted.y > high:
            self.sub_heading = -self.sub_heading
        # Small correlated wandering prevents a mechanically perfect escape line.
        self.sub_heading += math.radians(self.rng.uniform(-1.2, 1.2))
        self.submarine.position = Point(
            clamp(
                self.submarine.position.x
                + math.cos(self.sub_heading) * self.submarine.speed * dt_s,
                low,
                high,
            ),
            clamp(
                self.submarine.position.y
                + math.sin(self.sub_heading) * self.submarine.speed * dt_s,
                low,
                high,
            ),
        )
        self.submarine.track.append(self.submarine.position)

    def _move_attack(self, dt_s: float) -> None:
        if not self.attack_started or not self.last_contact:
            self.attack.track.append(Point(self.attack.position.x, self.attack.position.y))
            return
        target = self.last_contact.estimate
        move_toward(self.attack, target, dt_s)

    def _detect(self) -> None:
        search = self.config["search"]
        candidates: List[Tuple[Mobile, float, float]] = []
        candidates.extend(
            (vessel, search["detect_radius"], 0.58)
            for vessel in self.detect_vessels
        )
        candidates.extend(
            (uav, search["uav_radius"], search["contact_probability"])
            for uav in self.uavs
        )
        for source, radius, base_probability in candidates:
            separation = distance(source.position, self.submarine.position)
            if separation > radius:
                continue
            proximity = 1.0 - separation / radius
            probability = min(0.98, base_probability * (0.55 + 0.65 * proximity))
            if self.rng.random() > probability:
                continue
            error = search["contact_error"] * (0.35 + 0.65 * separation / radius)
            contact = Contact(
                self.time_s,
                source.id,
                source.name,
                Point(
                    self.submarine.position.x + self.rng.gauss(0, error),
                    self.submarine.position.y + self.rng.gauss(0, error),
                ),
                Point(self.submarine.position.x, self.submarine.position.y),
                separation,
            )
            self.contacts.append(contact)
            self.last_contact = contact
            if not self.detect_zigzag_started:
                self._start_detect_zigzag(contact.estimate)
            if not self.attack_started:
                self.attack_started = True
                self.attack_start_s = self.time_s
                self.attack.route_phase_ends = {
                    "standby_end_track_index": len(self.attack.track) - 1,
                    "attack_start_track_index": len(self.attack.track),
                }

    def _start_detect_zigzag(self, contact_center: Point) -> None:
        search = self.config["search"]
        half_height = search["detect_zigzag_half_height"]
        lane_centers = [
            self.config["detect_initial_random"]["detect_1_y"],
            self.config["detect_initial_random"]["detect_2_y"],
        ]
        for index, (vessel, lane_center) in enumerate(
            zip(self.detect_vessels, lane_centers)
        ):
            switch_index = len(vessel.track) - 1
            vessel.route = zigzag_route(
                search["detect_patrol_x_min"],
                search["detect_patrol_x_max"],
                lane_center - half_height,
                lane_center + half_height,
                search["detect_zigzag_columns"],
                index % 2 == 0,
            )
            vessel.route_index = 0
            vessel.route_phase_ends = {
                "horizontal_patrol_end_track_index": switch_index,
                "zigzag_start_track_index": switch_index + 1,
            }
        self.detect_zigzag_started = True
        self.detect_zigzag_start_s = self.time_s

    def _suspected_area(self) -> Dict:
        area_cfg = self.config["suspected_area"]
        if self.last_contact:
            age_s = self.time_s - self.last_contact.time_s
            center = self.last_contact.estimate
        else:
            age_s = self.time_s
            center = Point(*self.config["initial_positions"]["submarine"])
        radius = min(
            area_cfg["max_radius"],
            area_cfg["base_radius"]
            + self.submarine.speed * age_s * area_cfg["age_growth_factor"],
        )
        return {
            "time_s": round(self.time_s, 1),
            "center": center.as_list(),
            "radius": round(radius, 6),
            "age_s": round(age_s, 1),
        }

    def result(self) -> Dict:
        platforms = [*self.detect_vessels, self.attack, *self.uavs, self.submarine]
        return {
            "metadata": {
                "seed": self.config["seed"],
                "duration_s": self.config["duration_s"],
                "step_s": self.config["step_s"],
                "coordinate_system": "normalized Cartesian coordinates",
                "formation": "2 search vessels, 1 attack vessel, 6 UAVs",
                "detect_vessel_mode": "horizontal patrol before contact, lane-centered zigzag after contact",
                "detect_initial_positions_randomized": True,
                "attack_mode": "standby until first contact, then direct pursuit",
            },
            "platforms": {
                platform.id: {
                    "name": platform.name,
                    "track": [point.as_list() for point in platform.track],
                    "final_position": platform.position.as_list(),
                    "route": [point.as_list() for point in platform.route],
                    "route_phase_ends": platform.route_phase_ends,
                }
                for platform in platforms
            },
            "contacts": [contact.as_dict() for contact in self.contacts],
            "suspected_areas": self.suspected_history,
            "summary": {
                "contact_count": len(self.contacts),
                "first_contact_s": (
                    round(self.contacts[0].time_s, 1) if self.contacts else None
                ),
                "last_contact_s": (
                    round(self.contacts[-1].time_s, 1) if self.contacts else None
                ),
                "detect_zigzag_start_s": (
                    round(self.detect_zigzag_start_s, 1)
                    if self.detect_zigzag_start_s is not None
                    else None
                ),
                "attack_start_s": (
                    round(self.attack_start_s, 1)
                    if self.attack_start_s is not None
                    else None
                ),
                "final_suspected_area": self.suspected_history[-1],
            },
        }


COLORS = {
    "detect_1": "#0277bd",
    "detect_2": "#29b6f6",
    "attack": "#ef6c00",
    "submarine": "#d32f2f",
    "uav_1_1": "#5e35b1",
    "uav_1_2": "#7e57c2",
    "uav_1_3": "#9575cd",
    "uav_2_1": "#00897b",
    "uav_2_2": "#26a69a",
    "uav_2_3": "#80cbc4",
}


def decimate(points: Sequence[Sequence[float]], limit: int = 700) -> Sequence[Sequence[float]]:
    if len(points) <= limit:
        return points
    stride = max(1, math.ceil(len(points) / limit))
    sampled = list(points[::stride])
    if sampled[-1] != points[-1]:
        sampled.append(points[-1])
    return sampled


def svg_trajectory(result: Dict, config: Dict) -> str:
    width, height = 1600, 1050
    plot = (95, 105, 1120, 850)
    left, top, plot_width, plot_height = plot
    low, high = config["coordinate_bounds"]

    def project(point: Sequence[float]) -> Tuple[float, float]:
        x, y = point
        return (
            left + (x - low) / (high - low) * plot_width,
            top + (high - y) / (high - low) * plot_height,
        )

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        "<style>"
        "text{font-family:'Microsoft YaHei','Noto Sans CJK SC',sans-serif}"
        ".title{font-size:34px;font-weight:700;fill:#0f172a}"
        ".sub{font-size:17px;fill:#475569}"
        ".axis{font-size:15px;fill:#496776}"
        ".legend{font-size:17px;fill:#334155}"
        ".legend-small{font-size:15px;fill:#475569}"
        "</style>",
        '<rect width="100%" height="100%" fill="#f8fafc"/>',
        '<text x="65" y="52" class="title">2探1攻6机协同反潜航迹图</text>',
        (
            f'<text x="65" y="80" class="sub">仿真 {result["metadata"]["duration_s"]} s · '
            f'随机种子 {result["metadata"]["seed"]} · 半透明圆为最终疑似区</text>'
        ),
        f'<rect x="{left}" y="{top}" width="{plot_width}" height="{plot_height}" '
        'fill="#eaf5f8" stroke="#487f91" stroke-width="2"/>',
    ]

    for index in range(9):
        value = low + (high - low) * index / 8
        x = left + plot_width * index / 8
        y = top + plot_height * index / 8
        parts.extend(
            [
                f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_height}" '
                'stroke="#acd0d9" stroke-width="1"/>',
                f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_width}" y2="{y:.1f}" '
                'stroke="#acd0d9" stroke-width="1"/>',
                f'<text x="{x - 18:.1f}" y="{top + plot_height + 27}" class="axis">{value:.2f}</text>',
                f'<text x="38" y="{y + 5:.1f}" class="axis">{high - (high-low)*index/8:.2f}</text>',
            ]
        )

    final_area = result["summary"]["final_suspected_area"]
    area_x, area_y = project(final_area["center"])
    radius_px = final_area["radius"] / (high - low) * plot_width
    parts.append(
        f'<circle cx="{area_x:.1f}" cy="{area_y:.1f}" r="{radius_px:.1f}" '
        'fill="#f59e0b" fill-opacity="0.16" stroke="#d97706" '
        'stroke-width="2.5" stroke-dasharray="10 7"/>'
    )

    order = [
        "detect_1", "detect_2", "attack", "submarine",
        "uav_1_1", "uav_1_2", "uav_1_3", "uav_2_1", "uav_2_2", "uav_2_3",
    ]
    for platform_id in order:
        platform = result["platforms"][platform_id]
        points = " ".join(
            f"{x:.1f},{y:.1f}"
            for x, y in (project(point) for point in decimate(platform["track"]))
        )
        width_px = 4.0 if platform_id in {"detect_1", "detect_2", "attack", "submarine"} else 2.2
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{COLORS[platform_id]}" '
            f'stroke-width="{width_px}" stroke-linecap="round" stroke-linejoin="round" opacity="0.9"/>'
        )
        end_x, end_y = project(platform["final_position"])
        parts.append(
            f'<circle cx="{end_x:.1f}" cy="{end_y:.1f}" r="5.5" '
            f'fill="{COLORS[platform_id]}" stroke="white" stroke-width="2"/>'
        )
        switch_index = platform.get("route_phase_ends", {}).get(
            "horizontal_patrol_end_track_index"
        )
        if isinstance(switch_index, int) and switch_index >= 0:
            switch_point = platform["track"][switch_index]
            switch_x, switch_y = project(switch_point)
            parts.append(
                f'<rect x="{switch_x - 5:.1f}" y="{switch_y - 5:.1f}" width="10" height="10" '
                f'fill="{COLORS[platform_id]}" stroke="white" stroke-width="2" '
                f'transform="rotate(45 {switch_x:.1f} {switch_y:.1f})"/>'
            )

    contact_points = result["contacts"]
    for contact in decimate([item["estimate"] for item in contact_points], 160):
        cx, cy = project(contact)
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.6" fill="#facc15" '
            'stroke="#92400e" stroke-width="0.8" opacity="0.8"/>'
        )

    legend_x, legend_y = 1260, 140
    parts.append(f'<text x="{legend_x}" y="110" class="title" style="font-size:24px">图例</text>')
    for index, platform_id in enumerate(order):
        y = legend_y + index * 36
        name = html.escape(result["platforms"][platform_id]["name"])
        marker = (
            f'<polygon points="{legend_x + 24},{y - 7} {legend_x + 32},{y + 7} '
            f'{legend_x + 16},{y + 7}" fill="{COLORS[platform_id]}" stroke="white" stroke-width="1"/>'
            if platform_id.startswith("uav_")
            else f'<circle cx="{legend_x + 24}" cy="{y}" r="5" fill="{COLORS[platform_id]}" '
            'stroke="white" stroke-width="1"/>'
        )
        parts.extend(
            [
                f'<line x1="{legend_x}" y1="{y}" x2="{legend_x + 48}" y2="{y}" '
                f'stroke="{COLORS[platform_id]}" stroke-width="4"/>',
                marker,
                f'<text x="{legend_x + 62}" y="{y + 6}" class="legend">{name}</text>',
            ]
        )
    summary = result["summary"]
    parts.extend(
        [
            f'<text x="{legend_x}" y="525" class="title" style="font-size:21px">态势标记</text>',
            f'<circle cx="{legend_x + 10}" cy="557" r="4" fill="#facc15" stroke="#92400e" stroke-width="1"/>',
            f'<text x="{legend_x + 28}" y="563" class="legend">有效探测点</text>',
            f'<circle cx="{legend_x + 10}" cy="592" r="11" fill="#f59e0b" fill-opacity="0.18" '
            'stroke="#d97706" stroke-width="2" stroke-dasharray="5 4"/>',
            f'<text x="{legend_x + 28}" y="598" class="legend">老化疑似区</text>',
            f'<line x1="{legend_x}" y1="627" x2="{legend_x + 48}" y2="627" '
            'stroke="#64748b" stroke-width="3"/>',
            f'<text x="{legend_x + 62}" y="633" class="legend">平行进场段</text>',
            f'<polyline points="{legend_x},667 {legend_x + 16},654 {legend_x + 32},680 '
            f'{legend_x + 48},667" fill="none" stroke="#64748b" stroke-width="3"/>',
            f'<text x="{legend_x + 62}" y="673" class="legend">锯齿扫掠段</text>',
            f'<rect x="{legend_x + 5}" y="692" width="10" height="10" fill="#0277bd" '
            f'stroke="white" stroke-width="1" transform="rotate(45 {legend_x + 10} 697)"/>',
            f'<text x="{legend_x + 28}" y="703" class="legend-small">探潜艇转Z字点</text>',
            f'<text x="{legend_x}" y="725" class="title" style="font-size:21px">探测摘要</text>',
            f'<text x="{legend_x}" y="760" class="legend-small">有效接触：{summary["contact_count"]} 次</text>',
            f'<text x="{legend_x}" y="790" class="legend-small">首次接触：{summary["first_contact_s"]} s</text>',
            f'<text x="{legend_x}" y="820" class="legend-small">末次接触：{summary["last_contact_s"]} s</text>',
            f'<text x="{legend_x}" y="850" class="legend-small">疑似区老化：{final_area["age_s"]} s</text>',
            f'<text x="{legend_x}" y="880" class="legend-small">疑似区半径：{final_area["radius"]:.3f}</text>',
            (
                f'<text x="95" y="1010" class="sub">探潜艇：远距横向巡逻，'
                f'{summary["detect_zigzag_start_s"]} s 首次接触后各自在原巡逻线附近转入Z字搜索；'
                '无人机平行进场后锯齿扫掠。</text>'
            ),
            "</svg>",
        ]
    )
    return "\n".join(parts)


def load_config(path: Path) -> Dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_outputs(result: Dict, config: Dict, output_dir: Path) -> Tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "trajectory_result.json"
    svg_path = output_dir / "trajectory_map.svg"
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    with svg_path.open("w", encoding="utf-8") as handle:
        handle.write(svg_trajectory(result, config))
    return json_path, svg_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the 2-search/1-attack/6-UAV backend simulation.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, help="Override the scenario random seed.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    if args.seed is not None:
        config["seed"] = args.seed
    result = TrajectorySimulation(config).run()
    json_path, svg_path = write_outputs(result, config, args.output_dir)
    summary = result["summary"]
    print(f"JSON: {json_path}")
    print(f"SVG:  {svg_path}")
    print(
        "contacts={contact_count}, first={first_contact_s}s, "
        "last={last_contact_s}s, suspected_radius={radius}".format(
            radius=summary["final_suspected_area"]["radius"],
            **summary,
        )
    )


if __name__ == "__main__":
    main()
