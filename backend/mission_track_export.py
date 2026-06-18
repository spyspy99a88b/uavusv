"""Run the main ASW simulation and export its tracks without the frontend.

Outputs a detailed SVG and a dependency-free PNG generated with Python's
standard library. The exported tracks come from backend.sim.Simulation, so the
image reflects the same cooperative task logic used by FastAPI/WebSocket.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import random
import struct
import zlib
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

from backend.sim.scenario import load_scenario
from backend.sim.simulation import Simulation


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data" / "mission_track_export"

COLORS = {
    "detect_boat_1": "#0284c7",
    "detect_boat_2": "#38bdf8",
    "attack_boat": "#ea580c",
    "submarine": "#dc2626",
    "estimate": "#f59e0b",
    "small": "#16a34a",
    "medium": "#7c3aed",
    "large": "#0f766e",
    "escape": "#ef4444",
}


def run_simulation(
    scenario_id: str, duration_s: float | None, step_s: float, seed: int
) -> Tuple[Simulation, Dict]:
    random.seed(seed)
    simulation = Simulation(load_scenario(template_id=scenario_id))
    max_time = duration_s or simulation.config["simulation"]["maxTimeS"]
    phase_history = []
    while (
        simulation.time_s < max_time
        and simulation.mission_outcome == "RUNNING"
    ):
        frame = simulation.step(min(step_s, max_time - simulation.time_s))
        if not phase_history or phase_history[-1]["phase"] != frame["phase"]:
            phase_history.append(
                {"timeS": frame["timeS"], "phase": frame["phase"]}
            )
    return simulation, {
        "scenario": scenario_id,
        "seed": seed,
        "timeS": simulation.time_s,
        "outcome": simulation.mission_outcome,
        "phaseHistory": phase_history,
        "escapeArea": simulation.escape_area,
        "escapeAreaGeneration": simulation.escape_area_generation,
        "cooperativeMode": simulation.cooperative_mode,
    }


def collect_series(simulation: Simulation) -> List[Dict]:
    series = []
    for boat in simulation.detect_boats:
        series.append(
            {
                "name": boat.name,
                "legend": f"DETECT USV {len(series) + 1}",
                "color": COLORS.get(boat.id, "#0284c7"),
                "width": 4,
                "track": boat.track,
            }
        )
    series.append(
        {
            "name": simulation.attack_boat.name,
            "legend": "ATTACK USV",
            "color": COLORS["attack_boat"],
            "width": 4,
            "track": simulation.attack_boat.track,
        }
    )
    series.append(
        {
            "name": simulation.target.name,
            "legend": "SUBMARINE",
            "color": COLORS["submarine"],
            "width": 4,
            "track": simulation.target.track,
        }
    )
    for uav in simulation.uavs:
        if len(uav.track) < 2:
            continue
        series.append(
            {
                "name": f"{uav.name} ({uav.uav_type_label})",
                "legend": {
                    "small": "DISPOSABLE UAV",
                    "medium": "RECOVERABLE UAV",
                    "large": "SHORE UAV",
                }.get(uav.uav_type, "UAV"),
                "color": COLORS.get(uav.uav_type, "#2563eb"),
                "width": 3,
                "track": uav.track,
            }
        )
    return series


def export(simulation: Simulation, summary: Dict, output_dir: Path) -> List[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    series = collect_series(simulation)
    bounds = track_bounds(series)
    svg_path = output_dir / "cooperative_asw_tracks.svg"
    png_path = output_dir / "cooperative_asw_tracks.png"
    json_path = output_dir / "cooperative_asw_summary.json"
    svg_path.write_text(
        render_svg(simulation, summary, series, bounds), encoding="utf-8"
    )
    render_png(simulation, series, bounds, png_path)
    json_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return [png_path, svg_path, json_path]


def track_bounds(series: Sequence[Dict]) -> Dict[str, float]:
    points = [point for item in series for point in item["track"]]
    south = min(point.lat for point in points)
    north = max(point.lat for point in points)
    west = min(point.lon for point in points)
    east = max(point.lon for point in points)
    lat_pad = max((north - south) * 0.08, 0.008)
    lon_pad = max((east - west) * 0.08, 0.008)
    return {
        "south": south - lat_pad,
        "north": north + lat_pad,
        "west": west - lon_pad,
        "east": east + lon_pad,
    }


def projector(bounds: Dict[str, float], plot: Tuple[int, int, int, int]):
    x, y, width, height = plot

    def project(point) -> Tuple[float, float]:
        px = x + (point.lon - bounds["west"]) / (
            bounds["east"] - bounds["west"]
        ) * width
        py = y + (bounds["north"] - point.lat) / (
            bounds["north"] - bounds["south"]
        ) * height
        return px, py

    return project


def render_svg(
    simulation: Simulation,
    summary: Dict,
    series: Sequence[Dict],
    bounds: Dict[str, float],
) -> str:
    width, height = 1800, 1200
    plot = (120, 120, 1320, 960)
    project = projector(bounds, plot)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<style>text{font-family:'Microsoft YaHei','Noto Sans CJK SC',sans-serif}</style>",
        '<rect width="1800" height="1200" fill="#f8fafc"/>',
        '<rect x="120" y="120" width="1320" height="960" fill="#eaf5f8" stroke="#315f70" stroke-width="2"/>',
        '<text x="70" y="58" font-size="36" font-weight="700" fill="#0f172a">艇机协同反潜任务轨迹图</text>',
        (
            f'<text x="70" y="94" font-size="20" fill="#475569">'
            f'场景 {html.escape(summary["scenario"])} · 仿真 {summary["timeS"]:.0f}s · '
            f'结果 {html.escape(summary["outcome"])} · 逃逸区代次 {summary["escapeAreaGeneration"]}'
            "</text>"
        ),
    ]
    for index in range(9):
        gx = plot[0] + plot[2] * index / 8
        gy = plot[1] + plot[3] * index / 8
        parts.append(
            f'<path d="M {gx:.1f} {plot[1]} V {plot[1] + plot[3]} M {plot[0]} {gy:.1f} H {plot[0] + plot[2]}" stroke="#a7cbd5" stroke-width="1"/>'
        )

    if simulation.escape_area:
        center_dict = simulation.escape_area["center"]
        center = type(simulation.target.position)(
            center_dict["lat"], center_dict["lon"]
        )
        cx, cy = project(center)
        east = type(center)(
            center.lat,
            center.lon
            + simulation.escape_area["radiusM"]
            / max(1.0, 111320 * math.cos(math.radians(center.lat))),
        )
        north = type(center)(
            center.lat + simulation.escape_area["radiusM"] / 111320,
            center.lon,
        )
        rx = abs(project(east)[0] - cx)
        ry = abs(project(north)[1] - cy)
        parts.append(
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{COLORS["escape"]}" fill-opacity="0.08" stroke="{COLORS["escape"]}" stroke-width="3" stroke-dasharray="12 8"/>'
        )
        parts.append(
            f'<text x="{cx + 12:.1f}" y="{cy - ry - 10:.1f}" font-size="20" fill="#b91c1c">Escape Area · aging {simulation.escape_area["agingTimeS"]:.0f}s · R {simulation.escape_area["radiusM"]:.0f}m</text>'
        )

    for item in series:
        points = " ".join(
            f"{x:.1f},{y:.1f}" for x, y in map(project, item["track"])
        )
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{item["color"]}" stroke-width="{item["width"]}" stroke-linecap="round" stroke-linejoin="round" opacity="0.92"/>'
        )
        x, y = project(item["track"][-1])
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{item["color"]}" stroke="white" stroke-width="2"/>'
        )

    parts.append('<text x="1490" y="150" font-size="26" font-weight="700" fill="#0f172a">图例</text>')
    cursor_y = 195
    for item in series:
        parts.append(
            f'<line x1="1490" y1="{cursor_y}" x2="1545" y2="{cursor_y}" stroke="{item["color"]}" stroke-width="{item["width"] + 1}"/>'
        )
        parts.append(
            f'<text x="1560" y="{cursor_y + 7}" font-size="18" fill="#334155">{html.escape(item["name"])}</text>'
        )
        cursor_y += 38
    parts.append(
        f'<text x="1490" y="{cursor_y + 20}" font-size="18" fill="#64748b">红色虚线：最终逃逸区</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def render_png(
    simulation: Simulation,
    series: Sequence[Dict],
    bounds: Dict[str, float],
    path: Path,
) -> None:
    canvas = RasterCanvas(1800, 1200, "#f8fafc")
    plot = (120, 120, 1320, 960)
    project = projector(bounds, plot)
    canvas.fill_rect(*plot, "#eaf5f8")
    for index in range(9):
        gx = int(plot[0] + plot[2] * index / 8)
        gy = int(plot[1] + plot[3] * index / 8)
        canvas.line(gx, plot[1], gx, plot[1] + plot[3], "#a7cbd5", 1)
        canvas.line(plot[0], gy, plot[0] + plot[2], gy, "#a7cbd5", 1)
    if simulation.escape_area:
        center_dict = simulation.escape_area["center"]
        center = type(simulation.target.position)(
            center_dict["lat"], center_dict["lon"]
        )
        cx, cy = project(center)
        edge = type(center)(
            center.lat,
            center.lon
            + simulation.escape_area["radiusM"]
            / max(1.0, 111320 * math.cos(math.radians(center.lat))),
        )
        radius_px = abs(project(edge)[0] - cx)
        canvas.circle(int(cx), int(cy), int(radius_px), COLORS["escape"], 3)
    for item in series:
        canvas.polyline(
            [project(point) for point in item["track"]],
            item["color"],
            item["width"],
        )
        x, y = project(item["track"][-1])
        canvas.disc(int(x), int(y), 7, item["color"])
    legend_y = 160
    canvas.fill_rect(1465, 115, 300, min(880, 110 + len(series) * 58), "#ffffff")
    canvas.draw_text(1490, 130, "LEGEND", "#0f172a", scale=5)
    legend_y = 195
    for item in series:
        canvas.line(1490, legend_y, 1560, legend_y, item["color"], 6)
        canvas.draw_text(
            1580, legend_y - 10, item["legend"], "#334155", scale=3
        )
        legend_y += 58
    canvas.line(1490, legend_y, 1560, legend_y, COLORS["escape"], 4)
    canvas.draw_text(1580, legend_y - 10, "ESCAPE AREA", "#334155", scale=3)
    canvas.write_png(path)


class RasterCanvas:
    def __init__(self, width: int, height: int, background: str):
        self.width = width
        self.height = height
        color = rgb(background)
        self.pixels = bytearray(bytes(color) * (width * height))

    def set_pixel(self, x: int, y: int, color: Tuple[int, int, int]) -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return
        index = (y * self.width + x) * 3
        self.pixels[index : index + 3] = bytes(color)

    def fill_rect(self, x: int, y: int, width: int, height: int, color: str):
        value = rgb(color)
        for py in range(y, y + height):
            for px in range(x, x + width):
                self.set_pixel(px, py, value)

    def disc(self, cx: int, cy: int, radius: int, color: str):
        value = rgb(color)
        for y in range(cy - radius, cy + radius + 1):
            extent = int(math.sqrt(max(0, radius * radius - (y - cy) ** 2)))
            for x in range(cx - extent, cx + extent + 1):
                self.set_pixel(x, y, value)

    def circle(self, cx: int, cy: int, radius: int, color: str, width: int = 1):
        value = rgb(color)
        for degree in range(360):
            angle = math.radians(degree)
            x = int(cx + math.cos(angle) * radius)
            y = int(cy + math.sin(angle) * radius)
            self.disc(x, y, max(1, width // 2), color)

    def line(
        self, x1: float, y1: float, x2: float, y2: float, color: str, width: int
    ):
        value = rgb(color)
        x1, y1, x2, y2 = map(int, (x1, y1, x2, y2))
        dx = abs(x2 - x1)
        sx = 1 if x1 < x2 else -1
        dy = -abs(y2 - y1)
        sy = 1 if y1 < y2 else -1
        error = dx + dy
        while True:
            radius = max(0, width // 2)
            for py in range(y1 - radius, y1 + radius + 1):
                for px in range(x1 - radius, x1 + radius + 1):
                    self.set_pixel(px, py, value)
            if x1 == x2 and y1 == y2:
                break
            double = 2 * error
            if double >= dy:
                error += dy
                x1 += sx
            if double <= dx:
                error += dx
                y1 += sy

    def polyline(self, points: Iterable[Tuple[float, float]], color: str, width: int):
        points = list(points)
        for first, second in zip(points, points[1:]):
            self.line(*first, *second, color, width)

    def draw_text(
        self, x: int, y: int, text: str, color: str, scale: int = 3
    ) -> None:
        value = rgb(color)
        cursor = x
        for character in text.upper():
            glyph = FONT_3X5.get(character, FONT_3X5["?"])
            for row, bits in enumerate(glyph):
                for column, bit in enumerate(bits):
                    if bit != "1":
                        continue
                    for py in range(scale):
                        for px in range(scale):
                            self.set_pixel(
                                cursor + column * scale + px,
                                y + row * scale + py,
                                value,
                            )
            cursor += 4 * scale

    def write_png(self, path: Path):
        raw = bytearray()
        stride = self.width * 3
        for row in range(self.height):
            raw.append(0)
            start = row * stride
            raw.extend(self.pixels[start : start + stride])
        signature = b"\x89PNG\r\n\x1a\n"
        ihdr = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        path.write_bytes(
            signature
            + png_chunk(b"IHDR", ihdr)
            + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + png_chunk(b"IEND", b"")
        )


def rgb(value: str) -> Tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    payload = chunk_type + data
    return (
        struct.pack(">I", len(data))
        + payload
        + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)
    )


FONT_3X5 = {
    " ": ("000", "000", "000", "000", "000"),
    "-": ("000", "000", "111", "000", "000"),
    "?": ("111", "001", "011", "000", "010"),
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("010", "101", "111", "101", "101"),
    "B": ("110", "101", "110", "101", "110"),
    "C": ("111", "100", "100", "100", "111"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "F": ("111", "100", "110", "100", "100"),
    "G": ("111", "100", "101", "101", "111"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "J": ("001", "001", "001", "101", "111"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("101", "111", "111", "111", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "P": ("111", "101", "111", "100", "100"),
    "Q": ("111", "101", "101", "111", "001"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("111", "100", "111", "001", "111"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
    "X": ("101", "101", "010", "101", "101"),
    "Y": ("101", "101", "010", "010", "010"),
    "Z": ("111", "001", "010", "100", "111"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export cooperative ASW tracks.")
    parser.add_argument(
        "--scenario",
        choices=("strait_blockade", "breakthrough_encirclement"),
        default="strait_blockade",
    )
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--step", type=float, default=40.0)
    parser.add_argument("--seed", type=int, default=20260614)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    simulation, summary = run_simulation(
        args.scenario, args.duration, args.step, args.seed
    )
    paths = export(simulation, summary, args.output)
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
