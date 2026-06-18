import math
from typing import List

from backend.sim.entities import Position
from backend.sim.motion import destination, offset_xy


def plan_sweep(area: dict, pattern: str, spacing_m: float, legs: int) -> List[Position]:
    center = Position(area["center"]["lat"], area["center"]["lon"])
    radius = area.get("radiusM", 1800.0)
    pattern = pattern.lower()
    if pattern == "grid":
        return _grid(center, radius, spacing_m, legs)
    if pattern == "fan":
        return _fan(center, radius, legs)
    return _stripes(center, radius, spacing_m, legs)


def plan_tracking_zigzag(
    center: Position,
    heading_deg: float,
    lateral_m: float = 550.0,
    forward_step_m: float = 450.0,
    legs: int = 12,
) -> List[Position]:
    """Build an advancing alternating track around the target's predicted course."""
    start = destination(center, (heading_deg + 180) % 360, forward_step_m * 2)
    points = []
    for index in range(max(6, legs)):
        along = forward_step_m * index
        lane_center = destination(start, heading_deg, along)
        side_heading = (heading_deg + (90 if index % 2 == 0 else -90)) % 360
        points.append(destination(lane_center, side_heading, lateral_m))
    return points


def _stripes(center: Position, radius: float, spacing_m: float, legs: int) -> List[Position]:
    points = []
    start_y = -spacing_m * max(1, legs - 1) / 2
    for idx in range(legs):
        y = start_y + idx * spacing_m
        x1, x2 = -radius, radius
        if idx % 2:
            x1, x2 = x2, x1
        points.append(offset_xy(center, x1, y))
        points.append(offset_xy(center, x2, y))
    return points


def _grid(center: Position, radius: float, spacing_m: float, legs: int) -> List[Position]:
    points = _stripes(center, radius, spacing_m, legs)
    for idx in range(legs):
        x = -spacing_m * max(1, legs - 1) / 2 + idx * spacing_m
        y1, y2 = -radius, radius
        if idx % 2:
            y1, y2 = y2, y1
        points.append(offset_xy(center, x, y1))
        points.append(offset_xy(center, x, y2))
    return points


def _fan(center: Position, radius: float, legs: int) -> List[Position]:
    points = [center]
    for idx in range(max(3, legs)):
        angle = -70 + 140 * idx / max(1, legs - 1)
        east = math.sin(math.radians(angle)) * radius
        north = math.cos(math.radians(angle)) * radius
        points.append(offset_xy(center, east, north))
        points.append(center)
    return points
