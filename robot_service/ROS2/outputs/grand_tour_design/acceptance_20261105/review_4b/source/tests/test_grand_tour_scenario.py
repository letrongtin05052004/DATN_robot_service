import unittest
import copy
import sys
from pathlib import Path

sys.path.insert(0, '/home/tinle/DATN/robot_service/ROS2/scripts')
import grand_tour_scenario
from grand_tour_scenario import generate_scenario, validate

class TestGrandTourScenario(unittest.TestCase):
    def test_nominal_r1_valid(self):
        data = generate_scenario(1)
        self.assertEqual(data['round_id'], 1)
        self.assertEqual(data['direction'], 'ccw')
        self.assertEqual(len(data['obstacles']), 8)
        self.assertEqual(len(data['actors']), 5)
        self.assertEqual(len(data['checkpoints']), 9)

    def test_perturbed_r2_valid(self):
        data = generate_scenario(2)
        self.assertEqual(data['round_id'], 2)
        self.assertEqual(data['direction'], 'ccw')
        self.assertEqual(len(data['obstacles']), 8)
        self.assertEqual(len(data['actors']), 5)

    def test_reverse_r3_valid(self):
        data = generate_scenario(3)
        self.assertEqual(data['round_id'], 3)
        self.assertEqual(data['direction'], 'cw')
        self.assertEqual(len(data['obstacles']), 8)
        self.assertEqual(len(data['actors']), 5)
        self.assertEqual(len(data['checkpoints']), 10)

    def test_d2_route_cannot_walk_through_fixed_box(self):
        data = generate_scenario(1)
        d2 = next(a for a in data['actors'] if a['id'] == 'D2')
        d2['waypoints'] = [[0., -2., 11.025, 0.], [30., 6.5, 11.025, 0.]]
        with self.assertRaisesRegex(AssertionError, 'route intersects box'):
            validate(data)

    def test_home_approach_removed_and_d2_spawn_is_separated(self):
        for r in (1, 2, 3):
            data = generate_scenario(r)
            self.assertFalse(any('HomeApproach' in p['name'] for p in data['checkpoints']))
            if r in (1, 2):
                d2 = next(a for a in data['actors'] if a['id'] == 'D2')
                self.assertEqual(d2['waypoints'][0][1:3], [-2., 11.025])
                for box in data['obstacles'][:2]:
                    self.assertGreaterEqual(abs(box['x'] + 2.), 3.5)

    def test_checkpoint_cannot_be_inside_initial_actor(self):
        data = generate_scenario(1)
        actor = next(a for a in data['actors'] if a['id'] == 'D2')
        data['checkpoints'][0]['x'], data['checkpoints'][0]['y'] = actor['waypoints'][0][1:3]
        with self.assertRaisesRegex(AssertionError, 'checkpoint.*actor'):
            validate(data)

    def test_mutant_box_outside_aisle_fails_validation(self):
        data = generate_scenario(1)
        # Move S1 outside corridor (y=13.0 > 12.225)
        data['obstacles'][0]['y'] = 13.0
        with self.assertRaises(AssertionError):
            validate(data)

    def test_mutant_actor_overspeed_fails_validation(self):
        data = generate_scenario(1)
        # Change D1 waypoint to require 2.0 m/s
        data['actors'][0]['waypoints'][1][0] = 0.5  # dt = 0.5s for 1.85m -> 3.7 m/s
        with self.assertRaises(AssertionError):
            validate(data)

    def test_mutant_event_separation_fails_validation(self):
        data = generate_scenario(1)
        # Place S2 at x=-3.2, within 0.2m of D2 spawn (-3.0)
        data['obstacles'][1]['x'] = -3.2
        with self.assertRaises(AssertionError):
            validate(data)

if __name__ == '__main__':
    unittest.main()
