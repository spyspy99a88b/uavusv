import json
import tempfile
import unittest
from pathlib import Path

from backend.trajectory_backend import (
    DEFAULT_CONFIG,
    TrajectorySimulation,
    load_config,
    write_outputs,
)


class TrajectoryBackendTests(unittest.TestCase):
    def test_expected_formation_and_outputs(self):
        config = load_config(DEFAULT_CONFIG)
        config["duration_s"] = 6000
        result = TrajectorySimulation(config).run()

        self.assertEqual(len(result["platforms"]), 10)
        self.assertEqual(
            result["platforms"]["submarine"]["track"][0],
            [1.5, 2.0],
        )
        detect_1_start = result["platforms"]["detect_1"]["track"][0]
        detect_2_start = result["platforms"]["detect_2"]["track"][0]
        self.assertTrue(-2.0 <= detect_1_start[0] <= 2.0)
        self.assertTrue(-2.0 <= detect_2_start[0] <= 2.0)
        self.assertEqual(detect_1_start[1], -1.0)
        self.assertEqual(detect_2_start[1], -2.0)
        self.assertEqual(result["platforms"]["attack"]["track"][0], [0.0, -3.0])
        self.assertGreater(len(result["platforms"]["uav_1_1"]["track"]), 2)
        uav_route = result["platforms"]["uav_1_1"]["route"]
        phases = result["platforms"]["uav_1_1"]["route_phase_ends"]
        self.assertEqual(
            uav_route[phases["formation_end_route_index"]][1],
            uav_route[phases["parallel_transit_end_route_index"]][1],
        )
        self.assertNotEqual(
            uav_route[phases["parallel_transit_end_route_index"]][1],
            uav_route[phases["zigzag_start_route_index"]][1],
        )
        self.assertGreater(result["summary"]["contact_count"], 0)
        self.assertIsNotNone(result["summary"]["detect_zigzag_start_s"])
        self.assertEqual(
            result["summary"]["detect_zigzag_start_s"],
            result["summary"]["attack_start_s"],
        )
        for vessel_id in ("detect_1", "detect_2"):
            platform = result["platforms"][vessel_id]
            switch_index = platform["route_phase_ends"][
                "horizontal_patrol_end_track_index"
            ]
            patrol = platform["track"][: switch_index + 1]
            self.assertTrue(
                all(point[1] == patrol[0][1] for point in patrol),
                f"{vessel_id} should move horizontally before first contact",
            )
            self.assertGreater(
                abs(platform["track"][-1][1] - patrol[0][1]),
                0.02,
            )
        attack = result["platforms"]["attack"]
        standby_end = attack["route_phase_ends"]["standby_end_track_index"]
        self.assertTrue(
            all(point == [0.0, -3.0] for point in attack["track"][: standby_end + 1])
        )
        self.assertNotEqual(attack["final_position"], [0.0, -3.0])
        self.assertGreaterEqual(
            result["summary"]["final_suspected_area"]["radius"],
            config["suspected_area"]["base_radius"],
        )

        with tempfile.TemporaryDirectory() as directory:
            json_path, svg_path = write_outputs(result, config, Path(directory))
            self.assertTrue(json_path.exists())
            self.assertTrue(svg_path.exists())
            self.assertIn("<svg", svg_path.read_text(encoding="utf-8"))
            self.assertEqual(
                json.loads(json_path.read_text(encoding="utf-8"))["metadata"]["seed"],
                config["seed"],
            )


if __name__ == "__main__":
    unittest.main()
