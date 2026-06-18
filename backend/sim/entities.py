from dataclasses import dataclass, field
from typing import Dict, List, Optional

MPS_PER_KNOT = 0.514444


def knots_to_mps(knots: float) -> float:
    return knots * MPS_PER_KNOT


def mps_to_knots(mps: float) -> float:
    return mps / MPS_PER_KNOT


@dataclass
class Position:
    lat: float
    lon: float

    def to_dict(self) -> Dict[str, float]:
        return {"lat": self.lat, "lon": self.lon}


@dataclass
class PlatformState:
    id: str
    name: str
    kind: str
    position: Position
    heading_deg: float
    speed_mps: float
    status: str = "ready"
    track: List[Position] = field(default_factory=list)

    def snapshot(self) -> Dict:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.kind,
            "kind": self.kind,
            "position": self.position.to_dict(),
            "heading": round(self.heading_deg, 2),
            "headingDeg": round(self.heading_deg, 2),
            "speed": round(self.speed_mps, 2),
            "speedMps": round(self.speed_mps, 2),
            "speed_kn": round(mps_to_knots(self.speed_mps), 2),
            "speedKn": round(mps_to_knots(self.speed_mps), 2),
            "status": self.status,
            "track": [p.to_dict() for p in self.track[-1200:]],
        }


@dataclass
class SonarPlatform(PlatformState):
    sonar_range_m: float = 5000.0
    sonar_accuracy_m: float = 450.0
    attack_range_m: float = 0.0
    sonar_type: str = "coarse_towed_array"
    sonar_label: str = "粗线阵声纳"
    sonar_effective_range_m: float = 0.0
    sonar_stable_range_m: float = 0.0
    default_speed_mps: float = 0.0
    sonar_speed_mps: float = 0.0
    max_speed_mps: float = 0.0
    uav_inventory_summary: Dict[str, int] = field(default_factory=dict)

    def sonar_snapshot(self) -> Dict:
        data = self.snapshot()
        data["sonar_type"] = self.sonar_type
        data["sonar_range_m"] = self.sonar_range_m
        data["sonarRangeM"] = self.sonar_range_m
        data["sonarEffectiveRangeM"] = self.sonar_effective_range_m
        data["sonarStableRangeM"] = self.sonar_stable_range_m
        data["sonarType"] = self.sonar_type
        data["sonarLabel"] = self.sonar_label
        data["attackRangeM"] = self.attack_range_m
        data["uav_inventory_summary"] = self.uav_inventory_summary
        data["uavInventorySummary"] = self.uav_inventory_summary
        return data


@dataclass
class UAV(PlatformState):
    launched: bool = False
    parent_id: Optional[str] = "attack_boat"
    home_type: str = "platform"
    recoverable: bool = False
    uav_type: str = "small"
    uav_type_label: str = "小型一次性无人机"
    sensor_radius_m: float = 650.0
    strong_anomaly_radius_m: float = 250.0
    cruise_speed_mps: float = 35.0
    sweep_speed_mps: float = 22.0
    altitude_m: float = 100.0
    endurance_s: float = 1200.0
    magnetic_work_s: float = 800.0
    communication_range_m: float = 30000.0
    charge_time_s: float = 0.0
    mission_time_s: float = 0.0
    magnetic_time_s: float = 0.0
    charging_time_s: float = 0.0
    state_time_s: float = 0.0
    battery_ratio: float = 1.0
    task_type: str = "NONE"
    task_generation: int = 0
    route_planned_time_s: float = 0.0
    communication_status: str = "CONNECTED"
    color_status: str = "#E5E7EB"
    route: List[Position] = field(default_factory=list)
    route_index: int = 0
    tracking_start_index: Optional[int] = None
    magnetic_points: List[Dict] = field(default_factory=list)

    def snapshot(self) -> Dict:
        data = super().snapshot()
        remaining_flight = max(0.0, self.endurance_s - self.mission_time_s)
        remaining_magnetic = max(0.0, self.magnetic_work_s - self.magnetic_time_s)
        data.update(
            {
                "launched": self.launched,
                "parentId": self.parent_id,
                "home_type": self.home_type,
                "homeType": self.home_type,
                "home_platform_id": self.parent_id,
                "homePlatformId": self.parent_id,
                "recoverable": self.recoverable,
                "uavType": self.uav_type,
                "type": self.uav_type,
                "uavTypeLabel": self.uav_type_label,
                "sensorRadiusM": self.sensor_radius_m,
                "cruiseSpeedMps": self.cruise_speed_mps,
                "sweepSpeedMps": self.sweep_speed_mps,
                "altitude_m": self.altitude_m,
                "altitudeM": self.altitude_m,
                "battery_ratio": round(self.battery_ratio, 3),
                "batteryRatio": round(self.battery_ratio, 3),
                "missionTimeS": round(self.mission_time_s, 1),
                "enduranceS": self.endurance_s,
                "remaining_flight_time_sec": round(remaining_flight, 1),
                "remainingFlightS": round(remaining_flight, 1),
                "remaining_magnetic_work_time_sec": round(remaining_magnetic, 1),
                "remainingMagneticS": round(remaining_magnetic, 1),
                "task_type": self.task_type,
                "taskType": self.task_type,
                "taskGeneration": self.task_generation,
                "routePlannedTimeS": round(self.route_planned_time_s, 1),
                "communication_status": self.communication_status,
                "communicationStatus": self.communication_status,
                "color_status": self.color_status,
                "colorStatus": self.color_status,
                "route": [p.to_dict() for p in self.route],
                "trackingStartIndex": self.tracking_start_index,
            }
        )
        return data


@dataclass
class Submarine(PlatformState):
    stealth: float = 0.72
    maneuver_timer_s: float = 0.0
    exposure: float = 0.0


@dataclass
class TargetEstimate:
    position: Optional[Position] = None
    previous_position: Optional[Position] = None
    confidence: float = 0.0
    error_m: Optional[float] = None
    source: str = "none"
    heading_deg: Optional[float] = None
    speed_mps: Optional[float] = None
    position_error_estimate_m: Optional[float] = None
    update_time_s: Optional[float] = None

    def snapshot(self) -> Dict:
        return {
            "position": self.position.to_dict() if self.position else None,
            "confidence": round(self.confidence, 3),
            "errorM": round(self.error_m, 1) if self.error_m is not None else None,
            "source": self.source,
            "estimatedHeadingDeg": round(self.heading_deg, 1) if self.heading_deg is not None else None,
            "estimatedSpeedMps": round(self.speed_mps, 2) if self.speed_mps is not None else None,
            "estimatedSpeedKn": round(mps_to_knots(self.speed_mps), 2) if self.speed_mps is not None else None,
            "positionErrorEstimateM": (
                round(self.position_error_estimate_m, 1)
                if self.position_error_estimate_m is not None
                else None
            ),
            "updateTimeS": round(self.update_time_s, 1) if self.update_time_s is not None else None,
        }
