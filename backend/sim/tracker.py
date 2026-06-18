from dataclasses import dataclass

from backend.sim.entities import TargetEstimate


@dataclass
class TrackerState:
    tracking_seconds: float = 0.0
    confirmed: bool = False
    attack_solution: bool = False
    missile_launched: bool = False
    strike_success: bool = False


def update_tracker(state: TrackerState, estimate: TargetEstimate, dt_s: float, config: dict) -> TrackerState:
    confirm_confidence = config.get("confirmConfidence", 0.68)
    attack_confidence = config.get("attackConfidence", 0.78)
    attack_error_m = config.get("attackErrorM", 900.0)

    if estimate.confidence >= confirm_confidence:
        state.confirmed = True

    if estimate.confidence >= config.get("trackConfidence", 0.55):
        state.tracking_seconds += dt_s
    else:
        state.tracking_seconds = max(0.0, state.tracking_seconds - dt_s * 0.5)

    if (
        estimate.confidence >= attack_confidence
        and estimate.position_error_estimate_m is not None
        and estimate.position_error_estimate_m <= attack_error_m
        and state.tracking_seconds >= config.get("minTrackTimeS", 180)
    ):
        state.attack_solution = True
    return state
