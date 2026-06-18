import asyncio

from fastapi import WebSocket, WebSocketDisconnect

from backend.sim.db import save_simulation_result
from backend.sim.simulation import Simulation
from backend.sim.scenario import load_scenario
from backend.sim.entities import knots_to_mps


async def stream_simulation(websocket: WebSocket) -> None:
    await websocket.accept()
    config = load_scenario(
        template_id=websocket.query_params.get("scenarioId", "strait_blockade")
    )
    _apply_numeric_overrides(websocket, config)
    simulation = Simulation(config)
    run_event = asyncio.Event()
    run_event.set()
    step_lock = asyncio.Lock()
    control_task = asyncio.create_task(
        _receive_simulation_controls(websocket, run_event, step_lock)
    )
    last_frame = None
    completed = False
    try:
        async for frame in simulation.frames(run_event, step_lock):
            last_frame = frame
            await websocket.send_json(frame)
        else:
            completed = True
    except WebSocketDisconnect:
        return
    finally:
        control_task.cancel()
        await asyncio.gather(control_task, return_exceptions=True)
        if last_frame and completed:
            try:
                await websocket.close()
            except RuntimeError:
                pass
            save_simulation_result(last_frame)

async def _receive_simulation_controls(
    websocket: WebSocket,
    run_event: asyncio.Event,
    step_lock: asyncio.Lock,
) -> None:
    while True:
        message = await websocket.receive_json()
        action = message.get("action")
        if action == "pause":
            async with step_lock:
                run_event.clear()
            await websocket.send_json(
                {"type": "controlAck", "action": "pause", "paused": True}
            )
        elif action == "resume":
            run_event.set()
            await websocket.send_json(
                {"type": "controlAck", "action": "resume", "paused": False}
            )


def _query_int(websocket: WebSocket, name: str, default: int) -> int:
    try:
        value = int(websocket.query_params.get(name, default))
    except (TypeError, ValueError):
        return default
    return max(0, min(12, value))


def _query_float(websocket: WebSocket, name: str, default: float, min_value: float, max_value: float) -> float:
    try:
        value = float(websocket.query_params.get(name, default))
    except (TypeError, ValueError):
        return default
    return max(min_value, min(max_value, value))

def _query_choice(websocket: WebSocket, name: str, default: str, choices: set[str]) -> str:
    value = websocket.query_params.get(name, default)
    return value if value in choices else default


def _apply_numeric_overrides(websocket: WebSocket, config: dict) -> None:
    area = config["area"]
    if config.get("coordinate_mode") != "geodetic":
        area["width_m"] = _query_float(websocket, "areaWidthM", area["width_m"], 20000, 200000)
        area["height_m"] = _query_float(websocket, "areaHeightM", area["height_m"], 20000, 150000)
        area["blockade_line_y_m"] = _query_float(websocket, "blockadeLineYM", area["blockade_line_y_m"], 0, area["height_m"])
        area["center"] = {"lat": area["height_m"] / 2, "lon": area["width_m"] / 2}
        area["bounds"] = {"south": 0, "west": 0, "north": area["height_m"], "east": area["width_m"]}

    config["simulation"]["stepS"] = _query_float(websocket, "stepS", config["simulation"].get("stepS", 40), 1, 300)

    detect = config["detect_usv"]
    detect_kn = _query_float(websocket, "detectSpeedKn", detect["speed_kn"][0], 0, 60)
    detect["speed_kn"] = [detect_kn, detect_kn]
    detect["speed_mps"] = [knots_to_mps(detect_kn), knots_to_mps(detect_kn)]

    attack_boat = config["attack_usv"]
    attack_kn = _query_float(websocket, "attackSpeedKn", attack_boat["speed_kn"][0], 0, 80)
    attack_boat["speed_kn"] = [attack_kn, attack_kn]
    attack_boat["speed_mps"] = [knots_to_mps(attack_kn), knots_to_mps(attack_kn)]

    submarine = config["submarine"]
    submarine_kn = _query_float(websocket, "submarineSpeedKn", submarine["speed_kn"][0], 0, 40)
    submarine["speed_kn"] = [submarine_kn, submarine_kn]
    submarine["speed_mps"] = [knots_to_mps(submarine_kn), knots_to_mps(submarine_kn)]
    submarine["escape_speed_kn"] = submarine_kn
    submarine["evasion_probability"] = _query_float(websocket, "evasionProbability", submarine.get("evasion_probability", 0.25), 0, 1)
    submarine["stealth"] = _query_float(websocket, "submarineStealth", submarine.get("stealth", 0.66), 0, 1)

    fine = config["sonar"]["fine_towed_array"]
    fine["max_detection_range_m"] = _query_float(websocket, "fineMaxRangeM", fine["max_detection_range_m"], 1000, 50000)
    fine["stable_tracking_range_m"] = _query_float(websocket, "fineStableRangeM", fine["stable_tracking_range_m"], 1000, 40000)

    coarse = config["sonar"]["coarse_towed_array"]
    coarse["max_detection_range_m"] = _query_float(websocket, "coarseMaxRangeM", coarse["max_detection_range_m"], 1000, 50000)
    coarse["effective_detection_range_m"] = _query_float(websocket, "coarseEffectiveRangeM", coarse["effective_detection_range_m"], 1000, 40000)

    uav = config["uav"]
    types = uav["types"]
    loadouts = uav.setdefault("platform_loadouts", {})
    for platform_id, query_name, count_name, default_type, default_count in (
        ("detect_boat_1", "detectBoat1UavType", "detectBoat1UavCount", "medium", 2),
        ("detect_boat_2", "detectBoat2UavType", "detectBoat2UavCount", "small", 1),
        ("attack_boat", "attackBoatUavType", "attackBoatUavCount", "small", 1),
    ):
        current = loadouts.get(platform_id, {})
        loadouts[platform_id] = {
            "type": _query_choice(
                websocket,
                query_name,
                current.get("type", default_type),
                {"small", "medium"},
            ),
            "count": _query_int(
                websocket, count_name, current.get("count", default_count)
            ),
        }
    types["small"]["sensor_radius_m"] = _query_float(websocket, "smallUavRadiusM", types["small"]["sensor_radius_m"], 50, 5000)
    types["small"]["cruise_speed_mps"] = _query_float(websocket, "smallUavCruiseSpeedMps", types["small"]["cruise_speed_mps"], 5, 100)
    types["small"]["sweep_speed_mps"] = _query_float(websocket, "smallUavSweepSpeedMps", types["small"]["sweep_speed_mps"], 5, 80)
    types["small"]["max_flight_time_sec"] = _query_float(websocket, "smallUavFlightTimeS", types["small"]["max_flight_time_sec"], 60, 3600)
    types["small"]["max_magnetic_work_time_sec"] = _query_float(websocket, "smallUavMagTimeS", types["small"]["max_magnetic_work_time_sec"], 30, 3600)
    types["medium"]["sensor_radius_m"] = _query_float(websocket, "mediumUavRadiusM", types["medium"]["sensor_radius_m"], 50, 5000)
    types["medium"]["cruise_speed_mps"] = _query_float(websocket, "mediumUavCruiseSpeedMps", types["medium"]["cruise_speed_mps"], 5, 100)
    types["medium"]["sweep_speed_mps"] = _query_float(websocket, "mediumUavSweepSpeedMps", types["medium"]["sweep_speed_mps"], 5, 80)
    types["medium"]["max_flight_time_sec"] = _query_float(websocket, "mediumUavFlightTimeS", types["medium"]["max_flight_time_sec"], 60, 7200)
    types["medium"]["max_magnetic_work_time_sec"] = _query_float(websocket, "mediumUavMagTimeS", types["medium"]["max_magnetic_work_time_sec"], 30, 7200)
    types["large"]["sensor_radius_m"] = _query_float(websocket, "largeUavRadiusM", types["large"]["sensor_radius_m"], 50, 10000)
    types["large"]["cruise_speed_mps"] = _query_float(websocket, "largeUavCruiseSpeedMps", types["large"]["cruise_speed_mps"], 5, 150)
    types["large"]["sweep_speed_mps"] = _query_float(websocket, "largeUavSweepSpeedMps", types["large"]["sweep_speed_mps"], 5, 120)
    types["large"]["max_flight_time_sec"] = _query_float(websocket, "largeUavFlightTimeS", types["large"]["max_flight_time_sec"], 300, 20000)
    types["large"]["max_magnetic_work_time_sec"] = _query_float(websocket, "largeUavMagTimeS", types["large"]["max_magnetic_work_time_sec"], 60, 15000)

    magnetic = config["magnetic"]
    magnetic["effective_detection_radius_m"] = _query_float(websocket, "magneticDetectionRadiusM", magnetic["effective_detection_radius_m"], 50, 5000)
    magnetic["strong_anomaly_radius_m"] = _query_float(websocket, "strongAnomalyRadiusM", magnetic["strong_anomaly_radius_m"], 20, 2000)
    magnetic["anomaly_threshold_nT"] = _query_float(websocket, "anomalyThresholdNt", magnetic["anomaly_threshold_nT"], 1, 100)
    magnetic["false_alarm_probability"] = _query_float(websocket, "falseAlarmProbability", magnetic["false_alarm_probability"], 0, 1)

    attack = config["attack_solution"]
    attack["attack_solution_range_m"] = _query_float(websocket, "attackSolutionRangeM", attack["attack_solution_range_m"], 500, 20000)
    attack["recommended_attack_distance_m"] = _query_float(websocket, "recommendedAttackDistanceM", attack["recommended_attack_distance_m"], 100, 20000)
    attack["max_position_error_for_attack_m"] = _query_float(websocket, "attackErrorM", attack["max_position_error_for_attack_m"], 20, 3000)
    attack["attack_confidence_threshold"] = _query_float(websocket, "attackConfidence", attack["attack_confidence_threshold"], 0.1, 0.99)

    mission = config["mission"]
    mission["max_mission_time_sec"] = _query_float(websocket, "missionTimeS", mission["max_mission_time_sec"], 300, 20000)
    mission["required_tracking_time_sec"] = _query_float(websocket, "requiredTrackingTimeS", mission["required_tracking_time_sec"], 10, 2000)

    fusion = config["fusion"]
    fusion["confirmation_confidence_threshold"] = _query_float(websocket, "confirmationConfidence", fusion["confirmation_confidence_threshold"], 0.1, 0.99)
    fusion["tracking_confidence_threshold"] = _query_float(websocket, "trackingConfidence", fusion["tracking_confidence_threshold"], 0.1, 0.99)
    config["simulation"]["maxTimeS"] = mission["max_mission_time_sec"]
    config["tracker"]["confirmConfidence"] = fusion["confirmation_confidence_threshold"]
    config["tracker"]["trackConfidence"] = fusion["tracking_confidence_threshold"]
    config["tracker"]["attackConfidence"] = attack["attack_confidence_threshold"]
    config["tracker"]["attackErrorM"] = attack["max_position_error_for_attack_m"]
    config["tracker"]["attackRangeM"] = attack["attack_solution_range_m"]
    config["tracker"]["successErrorM"] = attack["max_position_error_for_attack_m"]
    config["tracker"]["successConfidence"] = attack["attack_confidence_threshold"]
    config["tracker"]["minTrackTimeS"] = mission["required_tracking_time_sec"]
