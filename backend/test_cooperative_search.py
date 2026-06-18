import random
import unittest

from backend.sim.cooperative_search import (
    calculate_escape_area,
    plan_usv_search_routes,
    plan_usv_staging_points,
)
from backend.sim.entities import Position
from backend.sim.motion import distance_m
from backend.sim.scenario import load_scenario
from backend.sim.simulation import Simulation


class CooperativeSearchTests(unittest.TestCase):
    def test_escape_area_expands_and_projects_with_information_age(self):
        config = {
            "baseRadiusM": 1000,
            "maxRadiusM": 12000,
            "minimumEscapeSpeedMps": 2,
            "maneuverGrowthMps": 1.5,
            "predictionFactor": 0.75,
            "confidencePenaltyM": 1000,
            "confidenceHalfLifeS": 300,
        }
        origin = Position(1000, 1000)
        fresh = calculate_escape_area(origin, 90, 4, 0, config, 0.8)
        aged = calculate_escape_area(origin, 90, 4, 300, config, 0.8)

        self.assertGreater(aged["radiusM"], fresh["radiusM"])
        self.assertGreater(aged["center"]["lon"], fresh["center"]["lon"])
        self.assertLess(aged["confidence"], fresh["confidence"])

    def test_usv_routes_use_distinct_lateral_sectors_and_staging_points(self):
        center = Position(1000, 1000)
        routes = plan_usv_search_routes(center, 4500, 0, 3, 900)
        staging = plan_usv_staging_points(center, 4500, 0, 3, 1800)

        self.assertEqual(len(routes), 3)
        lateral_ranges = [
            (min(point.lon for point in route), max(point.lon for point in route))
            for route in routes
        ]
        self.assertLessEqual(lateral_ranges[0][1], lateral_ranges[1][0])
        self.assertLessEqual(lateral_ranges[1][1], lateral_ranges[2][0])
        self.assertGreater(distance_m(staging[0], staging[1]), 1500)
        self.assertGreater(distance_m(staging[1], staging[2]), 1500)

    def test_lost_contact_creates_new_generation_and_retasks_active_uav(self):
        simulation = Simulation()
        simulation.time_s = 100
        simulation.estimate.position = Position(
            simulation.target.position.lat, simulation.target.position.lon
        )
        simulation.estimate.heading_deg = 15
        simulation.estimate.speed_mps = 3
        simulation.estimate.confidence = 0.9
        contact = {
            "platformId": simulation.detect_boats[0].id,
            "confidence": 0.8,
        }

        simulation._update_cooperative_mission([contact], [])
        self.assertEqual(simulation.escape_area_generation, 1)
        self.assertEqual(simulation.cooperative_mode, "COOPERATIVE_CONFIRM")
        self.assertEqual(len(simulation.usv_search_routes), 3)

        uav = simulation.uavs[0]
        uav.status = "TASK_SWEEP"
        uav.task_type = "TARGET_TRACK"
        uav.task_generation = 1
        simulation.tracker.confirmed = True
        simulation.confirmation_achieved = True
        simulation._update_cooperative_mission([], [])
        self.assertEqual(simulation.cooperative_mode, "COOPERATIVE_TRACK")

        simulation.time_s += (
            simulation.config["cooperative_search"]["contactFreshnessS"] + 1
        )
        simulation._update_cooperative_mission([], [])

        self.assertEqual(simulation.cooperative_mode, "ESCAPE_AREA_SEARCH")
        self.assertEqual(simulation.escape_area_generation, 2)
        self.assertEqual(uav.task_type, "FORWARD_ESCAPE_SEARCH")
        self.assertEqual(uav.task_generation, 2)
        self.assertEqual(uav.status, "TRANSIT_TO_AREA")

    def test_recoverable_uav_can_charge_and_launch_again(self):
        simulation = Simulation()
        uav = next(item for item in simulation.uavs if item.recoverable)
        uav.status = "CHARGING"
        uav.charge_time_s = 20
        uav.charging_time_s = 0
        uav.mission_time_s = 1200
        uav.task_type = "TARGET_TRACK"

        simulation._update_uavs(20)
        self.assertEqual(uav.status, "READY_HOME")
        self.assertEqual(uav.task_type, "NONE")

        simulation.escape_area_generation = 1
        simulation.escape_area = {
            "center": simulation.target.position.to_dict(),
            "radiusM": 3000,
            "predictedHeadingDeg": simulation.target.heading_deg,
        }
        simulation.sonar_contact_history.append({"type": "sonar"})
        simulation._dispatch_uavs()

        self.assertEqual(uav.status, "LAUNCHING")
        self.assertEqual(uav.task_type, "FORWARD_ESCAPE_SEARCH")
        self.assertEqual(uav.task_generation, 1)

    def test_usv_sweep_waits_until_entire_formation_is_staged(self):
        simulation = Simulation()
        simulation.escape_area = {
            "center": simulation.target.position.to_dict(),
            "radiusM": 4000,
            "predictedHeadingDeg": simulation.target.heading_deg,
        }
        simulation._prepare_usv_search_routes()
        boats = [*simulation.detect_boats, simulation.attack_boat]
        for boat in boats:
            boat.position = simulation.usv_search_routes[boat.id][0]

        simulation._guide_escape_area_search(1)
        self.assertTrue(simulation.usv_sweep_started)
        self.assertTrue(
            all(index == 1 for index in simulation.usv_route_indices.values())
        )

        simulation._guide_escape_area_search(1)
        self.assertTrue(
            all(
                boat.status == "ASSIGNED_SECTOR_LAWNMOWER_SEARCH"
                for boat in boats
            )
        )

    def test_confirmation_uav_reaches_target_area_before_tracking(self):
        random.seed(20260614)
        simulation = Simulation(load_scenario(template_id="strait_blockade"))
        reached = False
        for _ in range(150):
            if simulation.mission_outcome != "RUNNING":
                break
            simulation.step(40)
            if not simulation.estimate.position:
                continue
            for uav in simulation.uavs:
                if (
                    uav.task_type == "TARGET_CONFIRM"
                    and distance_m(uav.position, simulation.estimate.position)
                    <= simulation.config["cooperative_search"][
                        "confirmationRadiusM"
                    ]
                ):
                    reached = True
                    break
            if reached:
                break

        self.assertTrue(reached)


if __name__ == "__main__":
    unittest.main()
