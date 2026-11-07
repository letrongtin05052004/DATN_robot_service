import math
import unittest
import sys
import os

sys.path.insert(0, '/home/tinle/DATN/robot_service/ROS2/scripts')
from dynamic_speed_guard import YieldLatch

class TestYieldLatchKinematic(unittest.TestCase):
    def setUp(self):
        self.latch = YieldLatch()

    def test_kinematic_clear_release(self):
        """Case 2 normal crossing: person crosses and moves away with sufficient projected clearance."""
        # Corridor yaw = pi (West), robot at (6.67, 10.48), facing West (yaw = pi)
        # Person crosses from North (y > 10.48) to South (y < 10.48)
        robot = (6.67, 10.48, math.pi)
        corridor_yaw = math.pi
        
        # Arming at t=104.0: person at (5.75, 11.20) moving South (vy = -0.38)
        # ax = -sin(pi) = 0, ay = cos(pi) = -1
        # dx = 5.75 - 6.67 = -0.92, dy = 11.20 - 10.48 = 0.72
        # lat = -0.72 (North of robot)
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        
        self.latch.update(104.0, robot, corridor_yaw, [(tp, q)], evidence, [q])
        self.assertIn(id(q), self.latch.armed)
        
        # At t=104.95: person has crossed to South: y = 10.18 -> dy = -0.30 -> lat = +0.30
        q['x'] = 5.75; q['y'] = 10.18; q['vx'] = 0.0; q['vy'] = -0.38
        tp = (5.75, 10.18, 0.0, -0.38, 1.0)
        
        hold = self.latch.update(104.95, robot, corridor_yaw, [(tp, q)], [], [q])
        # Should release under kinematic clear
        self.assertEqual(len(hold), 0)
        self.assertNotIn(id(q), self.latch.armed)
        self.assertEqual(self.latch.exits[-1][1], 'clear')

    def test_reversing_person_does_not_clear(self):
        """Person crosses then reverses towards robot centerline -> moving_away is False -> keep latch."""
        robot = (6.67, 10.48, math.pi)
        corridor_yaw = math.pi
        
        # Arm from North
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        self.latch.update(104.0, robot, corridor_yaw, [(tp, q)], evidence, [q])
        
        # Person crosses to South (lat = +0.30) BUT reverses velocity to North (vy = +0.38)
        # lateral_v = ay * vy = (-1) * (+0.38) = -0.38
        # moving_away = lateral * lateral_v = 0.30 * (-0.38) < 0 -> FALSE!
        q['x'] = 5.75; q['y'] = 10.18; q['vx'] = 0.0; q['vy'] = 0.38
        tp = (5.75, 10.18, 0.0, 0.38, 1.0)
        
        hold = self.latch.update(104.95, robot, corridor_yaw, [(tp, q)], [], [q])
        self.assertEqual(len(hold), 1)
        self.assertIn(id(q), self.latch.armed)

    def test_standing_in_lane_does_not_kinematic_clear(self):
        """Person standing stationary in lane cannot release via kinematic_clear."""
        robot = (6.67, 10.48, math.pi)
        corridor_yaw = math.pi
        
        # Arm from North
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        self.latch.update(104.0, robot, corridor_yaw, [(tp, q)], evidence, [q])
        
        # Person standing in lane: y = 10.35 (lat = 0.13), vx = 0.13, vy = 0.01 (above MIN_SPEED 0.12 so not stopped)
        q['x'] = 5.75; q['y'] = 10.35; q['vx'] = 0.13; q['vy'] = 0.01
        tp = (5.75, 10.35, 0.13, 0.01, 1.0)
        
        hold = self.latch.update(104.95, robot, corridor_yaw, [(tp, q)], [], [q])
        self.assertEqual(len(hold), 1)
        self.assertIn(id(q), self.latch.armed)

    def test_slow_walker_not_enough_margin_holds(self):
        """Person crosses but walks very slowly (e.g. 0.15 m/s) -> pred_lat < 0.765 -> hold."""
        robot = (6.67, 10.48, math.pi)
        corridor_yaw = math.pi
        
        # Arm from North
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        self.latch.update(104.0, robot, corridor_yaw, [(tp, q)], evidence, [q])
        
        # At lat = 0.20, moving away slowly with vy = -0.15 (lateral_v = +0.15)
        # front = 0.92 -> dist_along = 0.40 -> T = 1.265
        # pred_lat = 0.20 + 0.15 * 1.265 = 0.39 < 0.765 -> MUST HOLD
        q['x'] = 5.75; q['y'] = 10.28; q['vx'] = 0.0; q['vy'] = -0.15
        tp = (5.75, 10.28, 0.0, -0.15, 1.0)
        
        hold = self.latch.update(104.5, robot, corridor_yaw, [(tp, q)], [], [q])
        self.assertEqual(len(hold), 1)
        self.assertIn(id(q), self.latch.armed)

if __name__ == '__main__':
    unittest.main()
