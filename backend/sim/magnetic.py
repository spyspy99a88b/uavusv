import math
import random
from typing import Dict, Optional

from backend.sim.entities import Submarine, UAV
from backend.sim.motion import destination, distance_m


def magnetic_anomaly(uav: UAV, submarine: Submarine, config: dict, rng: random.Random) -> Optional[Dict]:
    if not uav.launched or uav.status != "TASK_SWEEP":
        return None
    if uav.magnetic_time_s >= uav.magnetic_work_s:
        return None

    mode = (
        "fine"
        if uav.task_type == "FINE_SWEEP"
        else "reacquire"
        if uav.task_type == "SUPPLEMENT_SWEEP"
        else "coarse"
    )
    effective_radius = uav.sensor_radius_m or config.get("effective_detection_radius_m", 600)
    strong_radius = min(uav.strong_anomaly_radius_m, effective_radius * 0.46)
    threshold = config.get("anomaly_threshold_nT", 8)
    strong_threshold = config.get("strong_anomaly_threshold_nT", 20)
    false_alarm_probability = config.get("false_alarm_probability", 0.05)
    miss_probability = config.get("miss_detection_probability", 0.15)

    distance = distance_m(uav.position, submarine.position)
    altitude_factor = max(0.2, 1.0 - uav.altitude_m / 500.0)
    tonnage_factor = config.get("targetTonnageFactor", config.get("targetTonnageFactor", 1.0))
    base_signal = config.get("baseSignalNt", 58)
    noise = rng.gauss(0, config.get("noise_std_nT", config.get("noiseNt", 3)))
    radius = strong_radius if mode == "fine" else effective_radius
    signal = base_signal * tonnage_factor * altitude_factor * math.exp(-((distance / max(1, radius)) ** 2)) + noise

    false_alarm = rng.random() < false_alarm_probability
    missed = rng.random() < miss_probability
    if (signal < threshold or missed) and not false_alarm:
        return None

    if false_alarm:
        signal = rng.uniform(threshold, strong_threshold)
        cue_position = destination(uav.position, rng.uniform(0, 360), rng.uniform(500, 1600))
        confidence = 0.16
        anomaly_type = "false_alarm"
    else:
        cue_error = 520 if mode == "coarse" else 180 if mode == "fine" else 300
        confidence = min(0.98, max(0.12, signal / max(strong_threshold, 1)))
        cue_position = destination(submarine.position, rng.uniform(0, 360), abs(rng.gauss(0, cue_error * (1.1 - confidence))))
        anomaly_type = "strong_magnetic" if signal >= strong_threshold else "weak_magnetic"

    point = {
        "uavId": uav.id,
        "mode": mode,
        "type": anomaly_type,
        "timeS": round(uav.mission_time_s, 1),
        "position": uav.position.to_dict(),
        "targetCue": cue_position.to_dict(),
        "signalNt": round(signal, 2),
        "confidence": round(confidence, 3),
    }
    uav.magnetic_points.append(point)
    return point
