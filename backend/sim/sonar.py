import random
from typing import Dict, List

from backend.sim.entities import Position, SonarPlatform, Submarine
from backend.sim.motion import bearing_deg, destination, distance_m


def search_sonar(platforms: List[SonarPlatform], submarine: Submarine, rng: random.Random, config: Dict | None = None) -> List[Dict]:
    contacts = []
    for platform in platforms:
        distance = distance_m(platform.position, submarine.position)
        if distance > platform.sonar_range_m:
            continue

        quality = max(0.0, 1.0 - distance / platform.sonar_range_m)
        mode = _sonar_mode(platform, quality)
        mode_cfg = _mode_config(mode, config)
        detect_probability = min(0.95, mode_cfg["probability"] + quality * 0.22 - submarine.stealth * 0.08)
        if rng.random() > detect_probability:
            continue

        bearing = (bearing_deg(platform.position, submarine.position) + rng.gauss(0, mode_cfg["bearingErr"])) % 360.0
        noisy_distance = max(120.0, distance + rng.gauss(0, mode_cfg["rangeErrM"]))
        estimated = destination(platform.position, bearing, noisy_distance)
        contacts.append(
            {
                "platformId": platform.id,
                "platformName": platform.name,
                "type": "sonar",
                "sensorMode": mode,
                "bearingDeg": round(bearing, 1),
                "rangeM": round(noisy_distance, 1),
                "confidence": round(detect_probability, 3),
                "quality": round(quality, 3),
                "position": estimated.to_dict(),
                "timeS": None,
            }
        )
    return contacts


def probability_area_from_contacts(contacts: List[Dict], default_center: Position, radius_m: float) -> Dict:
    if not contacts:
        return {"center": default_center.to_dict(), "radiusM": radius_m, "confidence": 0.0}

    total_weight = sum(c["confidence"] for c in contacts)
    lat = sum(c["position"]["lat"] * c["confidence"] for c in contacts) / total_weight
    lon = sum(c["position"]["lon"] * c["confidence"] for c in contacts) / total_weight
    confidence = min(0.95, total_weight / max(1, len(contacts)) + 0.08 * (len(contacts) - 1))
    return {
        "center": {"lat": lat, "lon": lon},
        "radiusM": max(650.0, radius_m * (1.0 - confidence * 0.38)),
        "confidence": round(confidence, 3),
    }


def _sonar_mode(platform: SonarPlatform, quality: float) -> str:
    return platform.sonar_type


def _mode_config(mode: str, config: Dict | None) -> Dict:
    sonar = (config or {}).get("sonar", {})
    if mode == "fine_towed_array":
        fine = sonar.get("fine_towed_array", {})
        return {
            "bearingErr": fine.get("bearing_error_deg", 2),
            "rangeErrM": fine.get("range_error_m", 150),
            "probability": fine.get("tracking_probability", fine.get("detection_probability", 0.8)),
        }
    if mode == "variable_depth_sonar":
        vds = sonar.get("vds", {})
        return {
            "bearingErr": vds.get("bearing_error_deg", 3),
            "rangeErrM": vds.get("range_error_m", 250),
            "probability": vds.get("detection_probability", 0.75),
        }
    coarse = sonar.get("coarse_towed_array", {})
    return {
        "bearingErr": coarse.get("bearing_error_deg", 5),
        "rangeErrM": coarse.get("range_error_m", 500),
        "probability": coarse.get("detection_probability", 0.65),
    }
