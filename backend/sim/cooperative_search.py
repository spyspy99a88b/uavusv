import math
from typing import Dict, List

from backend.sim.entities import Position
from backend.sim.motion import destination


def calculate_escape_area(
    last_position: Position,
    heading_deg: float,
    speed_mps: float,
    aging_time_s: float,
    config: Dict,
    confidence: float = 0.0,
) -> Dict:
    aging_time_s = max(0.0, aging_time_s)
    prediction_factor = config.get("predictionFactor", 0.75)
    projected_distance = speed_mps * aging_time_s * prediction_factor
    center = destination(last_position, heading_deg, projected_distance)
    base_radius = config.get("baseRadiusM", 1200.0)
    speed_floor = config.get("minimumEscapeSpeedMps", 2.5)
    uncertainty_growth = max(speed_mps, speed_floor) * aging_time_s
    maneuver_growth = config.get("maneuverGrowthMps", 2.0) * aging_time_s
    confidence_penalty = config.get("confidencePenaltyM", 1800.0) * (
        1.0 - max(0.0, min(1.0, confidence))
    )
    radius = min(
        config.get("maxRadiusM", 12000.0),
        base_radius + uncertainty_growth + maneuver_growth + confidence_penalty,
    )
    aged_confidence = confidence * math.exp(
        -aging_time_s / max(1.0, config.get("confidenceHalfLifeS", 300.0))
    )
    return {
        "center": center.to_dict(),
        "radiusM": round(radius, 1),
        "agingTimeS": round(aging_time_s, 1),
        "predictedHeadingDeg": round(heading_deg % 360.0, 1),
        "predictedSpeedMps": round(speed_mps, 2),
        "confidence": round(aged_confidence, 3),
    }


def plan_usv_search_routes(
    center: Position,
    radius_m: float,
    heading_deg: float,
    count: int,
    spacing_m: float,
) -> List[List[Position]]:
    count = max(1, count)
    usable_radius = max(900.0, radius_m * 0.9)
    sector_width = usable_radius * 2.0 / count
    routes = []
    for index in range(count):
        lateral_center = -usable_radius + sector_width * (index + 0.5)
        lane_count = max(2, int(sector_width / max(250.0, spacing_m)) + 1)
        lane_spacing = sector_width / lane_count
        route = []
        for lane in range(lane_count):
            lateral = lateral_center - sector_width / 2 + lane_spacing * (lane + 0.5)
            first_forward = -usable_radius if lane % 2 == 0 else usable_radius
            second_forward = -first_forward
            route.append(
                _oriented_offset(center, heading_deg, first_forward, lateral)
            )
            route.append(
                _oriented_offset(center, heading_deg, second_forward, lateral)
            )
        routes.append(route)
    return routes


def plan_usv_staging_points(
    center: Position,
    radius_m: float,
    heading_deg: float,
    count: int,
    separation_m: float,
) -> List[Position]:
    rear_distance = max(700.0, radius_m * 0.75)
    return [
        _oriented_offset(
            center,
            heading_deg,
            -rear_distance,
            (index - (count - 1) / 2.0) * separation_m,
        )
        for index in range(count)
    ]


def plan_confirmation_route(
    center: Position,
    heading_deg: float,
    index: int,
    pattern: str = "expanding_square",
    radius_m: float = 900.0,
) -> List[Position]:
    search_center = destination(
        center,
        index * 90.0,
        min(radius_m * 0.3, 300.0) if index else 0.0,
    )
    if pattern == "orbit":
        return [
            destination(search_center, angle + index * 30.0, radius_m)
            for angle in range(0, 361, 45)
        ]
    if pattern == "zigzag":
        points = []
        for leg in range(10):
            forward = (leg - 4.5) * radius_m / 5.0
            lateral = radius_m * (0.65 if leg % 2 == 0 else -0.65)
            points.append(
                _oriented_offset(search_center, heading_deg, forward, lateral)
            )
        return points

    points = [search_center]
    step = radius_m / 4.0
    forward = 0.0
    lateral = 0.0
    direction = 0
    leg_length = 1
    for _ in range(8):
        for _ in range(2):
            if direction == 0:
                forward += leg_length * step
            elif direction == 1:
                lateral += leg_length * step
            elif direction == 2:
                forward -= leg_length * step
            else:
                lateral -= leg_length * step
            points.append(
                _oriented_offset(search_center, heading_deg, forward, lateral)
            )
            direction = (direction + 1) % 4
        leg_length += 1
    return points


def _oriented_offset(
    center: Position,
    heading_deg: float,
    forward_m: float,
    right_m: float,
) -> Position:
    point = destination(
        center,
        heading_deg if forward_m >= 0 else heading_deg + 180.0,
        abs(forward_m),
    )
    return destination(
        point,
        heading_deg + (90.0 if right_m >= 0 else -90.0),
        abs(right_m),
    )
