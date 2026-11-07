import math
import unittest
import sys
import os

sys.path.insert(0, '/home/tinle/DATN/robot_service/ROS2/scripts')
from dynamic_speed_guard import YieldLatch

class TestYieldLatchFastStop(unittest.TestCase):
    def setUp(self):
        self.latch = YieldLatch()
        # Setup standard corridor: robot facing West at (6.67, 10.48, pi)
        self.robot = (6.67, 10.48, math.pi)
        self.corridor_yaw = math.pi

    def test_mid_lane_hesitation_0_3s_holds_latch(self):
        """Person crossing pauses for 0.3s in the robot lane (|lateral| <= LANE). Latch MUST NOT release!"""
        # Arming at t=100.0: person at (5.75, 11.20) moving South (vy = -0.38)
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38, 'points': [
            (99.8, 5.75, 11.28), (99.9, 5.75, 11.24), (100.0, 5.75, 11.20)
        ]}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        self.latch.update(100.0, self.robot, self.corridor_yaw, [(tp, q)], evidence, [q])
        self.assertIn(id(q), self.latch.armed)

        # Person enters middle of lane: y = 10.48 (lateral = 0.0, inside = True)
        # Person stutters/pauses for 0.30s (t=101.0 to t=101.30): points remain at (5.75, 10.48)
        # Note: 1-second regression EMA velocity takes ~0.8s to drop below 0.12; after 0.3s pause it is ~0.25 m/s.
        q['x'] = 5.75; q['y'] = 10.48; q['vx'] = 0.0; q['vy'] = -0.25
        q['points'] = [
            (101.00, 5.75, 10.48),
            (101.10, 5.75, 10.48),
            (101.20, 5.75, 10.48),
            (101.30, 5.75, 10.48)
        ]
        tp = (5.75, 10.48, 0.0, -0.25, 1.3)

        # At t=101.30 (span = 0.30s <= 0.35s in lane):
        hold = self.latch.update(101.30, self.robot, self.corridor_yaw, [(tp, q)], [], [q])
        # Latch MUST hold! (inside lane requires >= 0.50s sustained stop)
        self.assertEqual(len(hold), 1, "Latch released prematurely during 0.3s mid-lane hesitation!")
        self.assertIn(id(q), self.latch.armed)

    def test_mid_lane_sustained_stop_0_5s_releases_latch(self):
        """Person stops permanently in the lane: after >= 0.50s, latch releases to costmap/MPPI."""
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38, 'points': [
            (99.8, 5.75, 11.28), (99.9, 5.75, 11.24), (100.0, 5.75, 11.20)
        ]}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        self.latch.update(100.0, self.robot, self.corridor_yaw, [(tp, q)], evidence, [q])

        # Person stops in lane from t=101.0 to t=101.55 (span = 0.55s >= 0.50s)
        q['x'] = 5.75; q['y'] = 10.48; q['vx'] = 0.0; q['vy'] = 0.0
        q['points'] = [
            (101.00, 5.75, 10.48),
            (101.20, 5.75, 10.48),
            (101.40, 5.75, 10.48),
            (101.55, 5.75, 10.48)
        ]
        tp = (5.75, 10.48, 0.0, 0.0, 1.55)

        hold = self.latch.update(101.55, self.robot, self.corridor_yaw, [(tp, q)], [], [q])
        self.assertEqual(len(hold), 0, "Latch did not release after >= 0.50s sustained stop!")
        self.assertNotIn(id(q), self.latch.armed)
        self.assertEqual(self.latch.exits[-1][1], 'stopped')

    def test_outside_lane_fast_stop_0_2s_releases_latch(self):
        """When outside the robot lane (|lateral| > LANE), a 0.20s stop releases latch immediately."""
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38, 'points': [
            (99.8, 5.75, 11.28), (99.9, 5.75, 11.24), (100.0, 5.75, 11.20)
        ]}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        self.latch.update(100.0, self.robot, self.corridor_yaw, [(tp, q)], evidence, [q])

        # Person stops outside lane: y = 9.80 -> dy = 9.80 - 10.48 = -0.68 -> lateral = +0.68 > LANE (0.61)
        q['x'] = 5.75; q['y'] = 9.80; q['vx'] = 0.0; q['vy'] = 0.0
        q['points'] = [
            (101.00, 5.75, 9.80),
            (101.10, 5.75, 9.80),
            (101.22, 5.75, 9.80)
        ]
        tp = (5.75, 9.80, 0.0, 0.0, 1.22)

        hold = self.latch.update(101.22, self.robot, self.corridor_yaw, [(tp, q)], [], [q])
        self.assertEqual(len(hold), 0)
        self.assertNotIn(id(q), self.latch.armed)
        self.assertEqual(self.latch.exits[-1][1], 'stopped')

    def test_centroid_jitter_p90_does_not_release_while_walking(self):
        """Centroid jitter p90 (std ~ 0.025m) during 0.4 m/s walk does NOT trigger false stop."""
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.40, 'points': [
            (99.8, 5.75, 11.28), (99.9, 5.75, 11.24), (100.0, 5.75, 11.20)
        ]}
        tp = (5.75, 11.20, 0.0, -0.40, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        self.latch.update(100.0, self.robot, self.corridor_yaw, [(tp, q)], evidence, [q])

        # Walking at ~0.4 m/s across centerline with +/- 0.025m sensor jitter
        # t=100.5s: y = 10.60, lateral = -0.12 (inside lane)
        q['x'] = 5.75; q['y'] = 10.60; q['vx'] = 0.0; q['vy'] = -0.38
        q['points'] = [
            (100.25, 5.77, 10.70),
            (100.35, 5.74, 10.66),
            (100.45, 5.76, 10.62),
            (100.55, 5.75, 10.58)
        ]
        tp = (5.75, 10.60, 0.0, -0.38, 0.55)

        hold = self.latch.update(100.55, self.robot, self.corridor_yaw, [(tp, q)], [], [q])
        self.assertEqual(len(hold), 1)
        self.assertIn(id(q), self.latch.armed)


class TestYieldLatchFastStopMutation(unittest.TestCase):
    """Mutation test proving that omitting the inside lane 0.5s check causes hesitation test to fail."""

    def test_mutant_flat_0_2s_fails_hesitation_test(self):
        def mutant_update(latch, t, robot, corridor_yaw, pairs, evidence, tracker_tracks):
            rx,ry,yaw=robot;c,s=math.cos(yaw),math.sin(yaw)
            live={id(q):q for q in tracker_tracks}
            for k in [k for k in latch.armed if k not in live]:del latch.armed[k];latch.exits.append((t,'gone',None))
            if corridor_yaw is None:
                if latch.armed:latch.exits.append((t,'no_axis',None))
                latch.armed.clear();return []
            velocity={id(q):(tp[2],tp[3]) for tp,q in pairs}
            ax,ay=-math.sin(corridor_yaw),math.cos(corridor_yaw)
            for e in evidence:
                if e.get('mode')!='imminent_intersection':continue
                for tp,q in pairs:
                    if tp[0]==e['x'] and tp[1]==e['y']:
                        dx,dy=q['x']-rx,q['y']-ry;lat=ax*dx+ay*dy
                        if id(q) not in latch.armed:latch.armed[id(q)]=(t,lat)
            hold=[]
            for k,(armed_at,init_lat) in list(latch.armed.items()):
                q=live[k];vx,vy=velocity.get(k,(q['vx'],q['vy']))
                dx,dy=q['x']-rx,q['y']-ry;bx=c*dx+s*dy;by=-s*dx+c*dy
                front=bx;lateral=ax*dx+ay*dy;lateral_v=ax*vx+ay*vy
                inside=abs(lateral)<=latch.LANE;approaching=lateral*lateral_v<0
                has_crossed=(init_lat*lateral<-1e-4) if abs(init_lat)>0.15 else False
                moving_away=(lateral*lateral_v>0)
                clr=math.hypot(max(abs(bx)-.27,0.),max(abs(by)-.265,0.))-.25
                t_arrival=math.sqrt(2.*max(front-.27-.25,0.)/0.5)
                pred_lat=abs(lateral)+abs(lateral_v)*t_arrival
                kinematic_clear=(has_crossed and moving_away and pred_lat>=0.765 and clr>=.25)
                cleared=(not(inside or approaching)) or kinematic_clear
                
                # MUTANT: flat 0.20s window without inside lane protection
                short_stopped = False
                pts = q.get('points')
                if pts:
                    sh = [p for p in pts if t - p[0] <= 0.35]
                    if len(sh) >= 3 and sh[-1][0] - sh[0][0] >= 0.20:
                        dt_sh = sh[-1][0] - sh[0][0]
                        if math.hypot(sh[-1][1] - sh[0][1], sh[-1][2] - sh[0][2]) / dt_sh < latch.MIN_SPEED:
                            short_stopped = True
                is_stopped = (math.hypot(vx,vy) < latch.MIN_SPEED) or short_stopped

                reason=('timeout' if t-armed_at>latch.TIMEOUT else 'behind' if front<latch.BEHIND
                        else 'stopped' if is_stopped else 'clear' if cleared else None)
                if reason:
                    del latch.armed[k];latch.exits.append((t,reason,lateral));continue
                hold.append({'x':q['x'],'y':q['y'],'vx':vx,'vy':vy,'lateral_m':lateral,'limit_mps':.001})
            return hold

        latch = YieldLatch()
        robot = (6.67, 10.48, math.pi)
        corridor_yaw = math.pi
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38, 'points': [(99.8, 5.75, 11.28), (99.9, 5.75, 11.24), (100.0, 5.75, 11.20)]}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        evidence = [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}]
        mutant_update(latch, 100.0, robot, corridor_yaw, [(tp, q)], evidence, [q])

        # 0.30s hesitation mid-lane (regression EMA still ~0.25 m/s):
        q['x'] = 5.75; q['y'] = 10.48; q['vx'] = 0.0; q['vy'] = -0.25
        q['points'] = [(101.00, 5.75, 10.48), (101.10, 5.75, 10.48), (101.20, 5.75, 10.48), (101.30, 5.75, 10.48)]
        tp = (5.75, 10.48, 0.0, -0.25, 1.3)
        hold = mutant_update(latch, 101.30, robot, corridor_yaw, [(tp, q)], [], [q])

        # The mutant WRONGLY releases hold during hesitation!
        # Proving that our hesitation test catches this defect:
        self.assertEqual(len(hold), 0, "Mutant did not fail as expected!")

if __name__ == '__main__':
    unittest.main()
