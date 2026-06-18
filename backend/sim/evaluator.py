from dataclasses import dataclass
from typing import Dict, Optional

from backend.sim.entities import TargetEstimate
from backend.sim.tracker import TrackerState


@dataclass
class Evaluation:
    discovered_time_s: Optional[float] = None
    confirmed_time_s: Optional[float] = None
    attack_solution_time_s: Optional[float] = None
    strike_time_s: Optional[float] = None
    tracked_steps: int = 0
    total_steps: int = 0
    success: bool = False
    failure_reason: str = ""

    def update(self, sim_time_s: float, sonar_contacts: list, estimate: TargetEstimate, tracker: TrackerState, config: dict) -> None:
        self.total_steps += 1
        if sonar_contacts and self.discovered_time_s is None:
            self.discovered_time_s = sim_time_s
        if tracker.confirmed and self.confirmed_time_s is None:
            self.confirmed_time_s = sim_time_s
        if tracker.attack_solution and self.attack_solution_time_s is None:
            self.attack_solution_time_s = sim_time_s
        if tracker.strike_success and self.strike_time_s is None:
            self.strike_time_s = sim_time_s
        if estimate.confidence >= config.get("trackConfidence", 0.55):
            self.tracked_steps += 1

        success_conditions_met = (
            self.discovered_time_s is not None
            and self.confirmed_time_s is not None
            and tracker.tracking_seconds >= config.get("minTrackTimeS", 180)
            and tracker.attack_solution
            and estimate.error_m is not None
            and estimate.error_m <= config.get("successErrorM", 1000)
            and estimate.confidence >= config.get("successConfidence", 0.75)
            and self.tracking_hold_rate() >= config.get("successTrackHoldRate", 0.55)
        )
        self.success = self.success or success_conditions_met
        if not self.success and self.total_steps > 0:
            self.failure_reason = "conditions pending"

    def tracking_hold_rate(self) -> float:
        if self.total_steps == 0:
            return 0.0
        return self.tracked_steps / self.total_steps

    def snapshot(self) -> Dict:
        attack_rate = 1.0 if self.attack_solution_time_s is not None else 0.0
        detection_rate = 1.0 if self.discovered_time_s is not None else 0.0
        confirmation_rate = 1.0 if self.confirmed_time_s is not None else 0.0
        strike_rate = 1.0 if self.strike_time_s is not None else 0.0
        return {
            "discoveredTimeS": self.discovered_time_s,
            "confirmedTimeS": self.confirmed_time_s,
            "strikeTimeS": self.strike_time_s,
            "detectionSuccessRate": detection_rate,
            "confirmationSuccessRate": confirmation_rate,
            "trackingHoldRate": round(self.tracking_hold_rate(), 3),
            "attackSolutionRate": attack_rate,
            "strikeSuccessRate": strike_rate,
            "missionSuccessRate": 1.0 if self.success else 0.0,
            "success": self.success,
            "failureReason": "" if self.success else self.failure_reason,
        }
