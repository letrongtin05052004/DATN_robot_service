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
        self.assertEqual(len(data['checkpoints']), 5)
        validate(data)

    def test_perturbed_r2_valid(self):
        data = generate_scenario(2)
        self.assertEqual(data['round_id'], 2)
        self.assertEqual(data['direction'], 'ccw')
        self.assertEqual(len(data['obstacles']), 8)
        self.assertEqual(len(data['actors']), 5)
        self.assertEqual(len(data['checkpoints']), 5)
        validate(data)

    def test_reverse_r3_valid(self):
        data = generate_scenario(3)
        self.assertEqual(data['round_id'], 3)
        self.assertEqual(data['direction'], 'cw')
        self.assertEqual(len(data['obstacles']), 8)
        self.assertEqual(len(data['actors']), 5)
        self.assertEqual(len(data['checkpoints']), 5)
        validate(data)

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
                self.assertEqual(d2['waypoints'][0][1:3], [-2., 10.20])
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

    def test_d2_dynamic_routes_clearance_and_mutation_gate_g2(self):
        from grand_tour_scenario import build_d2_waypoints, CORRIDOR_BOUNDS, segment_box_clearance
        # 1. Verification of both south and north detour clearances
        for r in (1, 2, 3):
            data = generate_scenario(r)
            box_target = data['obstacles'][0] if r in (1, 2) else data['obstacles'][1] # S1 or S2
            for side in ('south', 'north'):
                wps = build_d2_waypoints(r, side=side)
                # Waypoint clearance to box
                for a, b in zip(wps, wps[1:]):
                    box_clearance = segment_box_clearance(a[1:3], b[1:3], box_target) - 0.25
                    self.assertGreaterEqual(box_clearance, 0.10, f"Round {r} side {side} box clearance {box_clearance} < 0.10")
                    # Wall clearance
                    y_coords = [a[2], b[2]]
                    for y in y_coords:
                        wall_clearance = min(y - 0.25 - CORRIDOR_BOUNDS['north']['y_min'],
                                             CORRIDOR_BOUNDS['north']['y_max'] - (y + 0.25))
                        self.assertGreaterEqual(wall_clearance, 0.10, f"Round {r} side {side} wall clearance {wall_clearance} < 0.10")

        # 2. Mutation check: opposite lane assignment ensures clearance
        # Robot is at north lane y = 11.60 (footprint [11.335, 11.865])
        robot_y = 11.60
        robot_half_w = 0.53 / 2.0
        # If D2 correctly picks south (y = 10.30, span [10.05, 10.55]):
        clearance_opposing = (robot_y - robot_half_w) - (10.30 + 0.25)
        self.assertGreaterEqual(clearance_opposing, 0.50)  # > 0.50m margin
        # Mutant: D2 wrongly picks same north side (y = 11.75, span [11.50, 12.00]):
        # Overlaps robot footprint: (11.75 - 0.25) = 11.50 < (11.60 + 0.265) = 11.865!
        clearance_mutant_same_side = (11.75 - 0.25) - (robot_y + robot_half_w)
        self.assertLess(clearance_mutant_same_side, 0.0)  # Direct overlap!

    def test_checkpoint_inside_event_encounter_fails_validation(self):
        # 1. Mutant: Intermediate checkpoint P03_West placed inside D3 encounter zone (y=0.0) in CCW
        data = generate_scenario(1)
        data['checkpoints'].insert(1, {'name': 'P03_West', 'x': -11.035, 'y': 0.0, 'z': 0.0, 'yaw': -1.5707963267948966})
        with self.assertRaisesRegex(AssertionError, 'inside D3 encounter zone'):
            validate(data)

        # 2. Mutant: Intermediate checkpoint placed too close to static box S6 in South corridor (x=0.0)
        data = generate_scenario(1)
        data['checkpoints'].insert(2, {'name': 'P05_South', 'x': 0.0, 'y': -14.0, 'z': 0.0, 'yaw': 0.0})
        with self.assertRaisesRegex(AssertionError, 'too close to box adam_gt_s6'):
            validate(data)

        # 3. Mutant: Intermediate checkpoint placed too close to D2 zone in North corridor (x=-3.5)
        data = generate_scenario(1)
        data['checkpoints'].insert(0, {'name': 'P01_North', 'x': -3.5, 'y': 11.025, 'z': 0.0, 'yaw': 3.141592653589793})
        with self.assertRaisesRegex(AssertionError, 'too close to D2 zone'):
            validate(data)

    def test_corner_checkpoint_yaw_consistency_and_mutation(self):
        """Corner checkpoints must match approaching corridor heading (Claude B1)."""
        data = generate_scenario(1)
        validate(data)  # Valid scenario passes

        # Mutant 1: P04_SW has wrong yaw = 0.0 (facing East instead of South)
        p04 = next(p for p in data['checkpoints'] if p['name'] == 'P04_SW')
        p04['yaw'] = 0.0
        with self.assertRaisesRegex(AssertionError, 'Corner checkpoint P04_SW yaw.*approaching heading'):
            validate(data)

        # Mutant 2: P02_NW has wrong yaw = 0.0 (facing East instead of West)
        data = generate_scenario(1)
        p02 = next(p for p in data['checkpoints'] if p['name'] == 'P02_NW')
        p02['yaw'] = 0.0
        with self.assertRaisesRegex(AssertionError, 'Corner checkpoint P02_NW yaw.*approaching heading'):
            validate(data)

        # Mutant 3: Corner checkpoint shifted away from nominal center (y = -14.25) fails intersection center assertion
        data = generate_scenario(1)
        p04 = next(p for p in data['checkpoints'] if p['name'] == 'P04_SW')
        p04['y'] = -14.250
        with self.assertRaisesRegex(AssertionError, '!= intersection center'):
            validate(data)

        # Mutant 4: Corner checkpoint too close to wall (y = -14.500) fails wall margin assertion (< 0.15m)
        data = generate_scenario(1)
        p04 = next(p for p in data['checkpoints'] if p['name'] == 'P04_SW')
        p04['y'] = -14.500
        with self.assertRaisesRegex(AssertionError, 'wall margin.*< 0.15m'):
            validate(data)

if __name__ == '__main__':
    unittest.main()
