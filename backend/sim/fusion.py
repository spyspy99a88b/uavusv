from typing import Dict, List

from backend.sim.entities import Position, Submarine, TargetEstimate
from backend.sim.motion import bearing_deg, distance_m


def fuse_contacts(
    estimate: TargetEstimate,
    sonar_contacts: List[Dict],
    magnetic_points: List[Dict],
    submarine: Submarine,
    dt_s: float = 5.0,
) -> TargetEstimate:
    weighted_lat = 0.0
    weighted_lon = 0.0
    total_weight = 0.0

    if estimate.position and estimate.confidence > 0.05:
        predicted = estimate.position
        weighted_lat += predicted.lat * estimate.confidence * 0.7
        weighted_lon += predicted.lon * estimate.confidence * 0.7
        total_weight += estimate.confidence * 0.7

    for contact in sonar_contacts[-8:]:
        weight = contact.get("confidence", 0.3) * _sensor_weight(contact.get("sensorMode"))
        weighted_lat += contact["position"]["lat"] * weight
        weighted_lon += contact["position"]["lon"] * weight
        total_weight += weight

    useful_magnetic = [p for p in magnetic_points[-24:] if p.get("type") != "false_alarm"]
    for point in useful_magnetic:
        weight = point.get("confidence", 0.5) * (1.8 if point.get("mode") == "fine" else 1.25)
        magnetic_position = point.get("targetCue") or point["position"]
        weighted_lat += magnetic_position["lat"] * weight
        weighted_lon += magnetic_position["lon"] * weight
        total_weight += weight

    if total_weight <= 0:
        estimate.confidence = max(0.0, estimate.confidence - 0.018)
        estimate.position_error_estimate_m = min(8000.0, (estimate.position_error_estimate_m or 2500.0) + 80.0)
        return estimate

    previous = estimate.position
    estimate.previous_position = previous
    estimate.position = Position(weighted_lat / total_weight, weighted_lon / total_weight)
    if previous:
        moved = distance_m(previous, estimate.position)
        estimate.heading_deg = bearing_deg(previous, estimate.position) if moved > 15 else estimate.heading_deg
        estimate.speed_mps = moved / dt_s if moved > 15 else estimate.speed_mps

    sonar_boost = min(0.38, 0.07 * len(sonar_contacts[-8:]))
    valid_anomaly_bonus = 0.12 if len(useful_magnetic) >= 5 else 0.0
    fine_bonus = 0.1 if any(point.get("mode") == "fine" for point in useful_magnetic[-10:]) else 0.0
    magnetic_boost = min(0.68, 0.06 * len(useful_magnetic) + valid_anomaly_bonus + fine_bonus)
    estimate.confidence = min(0.99, max(estimate.confidence * 0.988, 0.12 + sonar_boost + magnetic_boost))
    estimate.error_m = distance_m(estimate.position, submarine.position)
    estimate.position_error_estimate_m = max(45.0, 620.0 * (1.0 - estimate.confidence) + estimate.error_m * 0.12)
    estimate.source = "sonar+magnetic" if useful_magnetic else "sonar"
    return estimate


def _sensor_weight(mode: str | None) -> float:
    return {
        "coarse_towed_array": 0.85,
        "variable_depth_sonar": 1.1,
        "fine_towed_array": 1.35,
    }.get(mode, 1.0)
