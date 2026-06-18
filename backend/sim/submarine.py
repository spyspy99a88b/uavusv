import random

from backend.sim.entities import Submarine, knots_to_mps
from backend.sim.motion import clamp_heading, move_platform


def update_submarine(submarine: Submarine, dt_s: float, config: dict, rng: random.Random) -> bool:
    submarine.maneuver_timer_s -= dt_s
    maneuvered = False

    escape_mode = config.get("escape_mode", False)
    if escape_mode:
        submarine.status = "ESCAPE"
        submarine.speed_mps = knots_to_mps(config.get("escape_speed_kn", 6))
    elif submarine.exposure > 0.72:
        submarine.status = "EVASIVE"
    elif submarine.exposure > 0.38:
        submarine.status = "CAUTIOUS"
    elif submarine.status != "ESCAPE":
        submarine.status = "NORMAL_TRANSIT"

    if submarine.status == "CAUTIOUS":
        submarine.speed_mps = max(config.get("cautiousSpeedMps", 4.0), submarine.speed_mps * 0.985)
    elif submarine.status == "EVASIVE":
        submarine.speed_mps = max(config.get("evasiveSpeedMps", 3.0), submarine.speed_mps * 0.96)

    if submarine.maneuver_timer_s <= 0:
        maneuver = config.get("maneuver", {})
        if submarine.status in {"EVASIVE", "ESCAPE"}:
            turn = maneuver.get("evasiveTurnDeg", 42)
            interval = maneuver.get("evasiveIntervalSRange", [45, 90])
        elif submarine.status == "CAUTIOUS":
            turn = maneuver.get("cautiousTurnDeg", 20)
            interval = maneuver.get("intervalSRange", [90, 160])
        else:
            turn = maneuver.get("maxTurnDeg", 10)
            interval = maneuver.get("intervalSRange", [120, 220])

        submarine.heading_deg = clamp_heading(submarine.heading_deg + rng.uniform(-turn, turn))
        if submarine.status == "NORMAL_TRANSIT":
            speed_min, speed_max = maneuver.get("speedMpsRange", [4.0, 7.0])
            submarine.speed_mps = rng.uniform(speed_min, speed_max)
        submarine.maneuver_timer_s = rng.uniform(*interval)
        maneuvered = True

    move_platform(submarine, dt_s)
    submarine.exposure = max(0.0, submarine.exposure - dt_s * config.get("exposureDecayPerS", 0.0015))
    return maneuvered
