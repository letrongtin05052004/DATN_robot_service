import json
import math
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, '/home/tinle/DATN/robot_service/ROS2/scripts')
from grand_tour_scenario import generate_scenario
from grand_tour_metrics import audit_grand_tour

class TestGrandTourMetrics(unittest.TestCase):
    def test_fabricated_incomplete_telemetry_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir)
            scenario = generate_scenario(1)

            # Mock events
            events = [
                {'kind': 'director_initialized', 'sim_seconds': 0.0},
                {'kind': 'actor_triggered', 'id': 'D1', 'sim_seconds': 5.0},
                {'kind': 'actor_cleared', 'id': 'D1', 'sim_seconds': 9.5},
                {'kind': 'actor_triggered', 'id': 'D2', 'sim_seconds': 20.0},
                {'kind': 'actor_cleared', 'id': 'D2', 'sim_seconds': 44.0},
                {'kind': 'actor_triggered', 'id': 'D3', 'sim_seconds': 60.0},
                {'kind': 'actor_cleared', 'id': 'D3', 'sim_seconds': 79.0},
                {'kind': 'actor_triggered', 'id': 'D4', 'sim_seconds': 120.0},
                {'kind': 'actor_cleared', 'id': 'D4', 'sim_seconds': 149.0},
                {'kind': 'actor_triggered', 'id': 'D5', 'sim_seconds': 170.0},
                {'kind': 'actor_cleared', 'id': 'D5', 'sim_seconds': 183.0},
            ]
            with (p / 'events.jsonl').open('w') as f:
                for e in events:
                    f.write(json.dumps(e) + '\n')

            # Mock trajectory (cruise >= 0.5 for > 3s, length ~95m)
            traj = []
            cur_x, cur_y = 8.0, 10.5
            t = 0.0
            for i in range(190):
                t += 1.0
                cur_x -= 0.5
                traj.append({'sim_seconds': t, 'x': cur_x, 'y': cur_y, 'yaw': math.pi, 'v': 0.55, 'w': 0.0})
            with (p / 'trajectory.jsonl').open('w') as f:
                for tr in traj:
                    f.write(json.dumps(tr) + '\n')

            # Mock result
            cps = []
            for cp in scenario['checkpoints']:
                cps.append({
                    'name': cp['name'],
                    'success': True,
                    'error_world': {'distance_xy_cm': 5.2, 'delta_position_cm': {'x': 3.1, 'y': -4.2}}
                })
            result = {
                'status': 'COMPLETED',
                'checkpoints': cps,
                'contacts': 0,
                'recoveries': 0
            }
            (p / 'result.json').write_text(json.dumps(result))

            audit = audit_grand_tour(p, scenario)
            self.assertTrue(audit['m1_checkpoints_pass'])
            self.assertFalse(audit['m2_contacts_pass'])
            self.assertFalse(audit['m5_speed_pass'])
            self.assertFalse(audit['event_valid_pass'])
            self.assertFalse(audit['overall_pass'])

    def test_home_radial_limit_cannot_be_bypassed_by_axis_limit(self):
        for distance, expected in [(9.99, True), (10.01, False), (14.58, False)]:
            with self.subTest(distance=distance), tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp)
                sc = generate_scenario(1)
                cps = [{'name': c['name'], 'success': True,
                        'error_world': {'distance_xy_cm': distance,
                            'delta_position_cm': {'x': distance, 'y': 0.}}}
                       for c in sc['checkpoints']]
                (p / 'result.json').write_text(json.dumps({'status': 'COMPLETED', 'checkpoints': cps}))
                self.assertEqual(audit_grand_tour(p, sc)['m1_checkpoints_pass'], expected)

    def test_no_evidence_is_not_zero_contacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit = audit_grand_tour(Path(tmp), generate_scenario(1))
            self.assertFalse(audit['m2_contacts_pass'])
            self.assertFalse(audit['overall_pass'])


if __name__ == '__main__':
    unittest.main()
