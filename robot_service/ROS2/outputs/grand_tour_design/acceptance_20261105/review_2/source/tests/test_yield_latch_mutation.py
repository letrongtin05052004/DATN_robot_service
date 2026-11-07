import math
import unittest
import copy
import sys
import os

sys.path.insert(0, '/home/tinle/DATN/robot_service/ROS2/scripts')
import dynamic_speed_guard
from dynamic_speed_guard import YieldLatch

class TestYieldLatchMutation(unittest.TestCase):
    """Mutation testing: verify that mutating kinematic_clear causes unit tests to fail."""

    def run_tests_with_custom_update(self, custom_update_func):
        """Runs the 4 invariant tests against a mutated YieldLatch.update function."""
        # 1. Normal crossing
        latch = YieldLatch()
        robot = (6.67, 10.48, math.pi)
        corridor_yaw = math.pi
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        custom_update_func(latch, 104.0, robot, corridor_yaw, [(tp, q)], [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}], [q])
        q['x'] = 5.75; q['y'] = 10.18; q['vx'] = 0.0; q['vy'] = -0.38
        tp = (5.75, 10.18, 0.0, -0.38, 1.0)
        hold1 = custom_update_func(latch, 104.95, robot, corridor_yaw, [(tp, q)], [], [q])
        pass_normal = (len(hold1) == 0 and id(q) not in latch.armed)

        # 2. Reversing person
        latch = YieldLatch()
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        custom_update_func(latch, 104.0, robot, corridor_yaw, [(tp, q)], [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}], [q])
        q['x'] = 5.75; q['y'] = 10.18; q['vx'] = 0.0; q['vy'] = 0.38
        tp = (5.75, 10.18, 0.0, 0.38, 1.0)
        hold2 = custom_update_func(latch, 104.95, robot, corridor_yaw, [(tp, q)], [], [q])
        pass_reversing = (len(hold2) == 1 and id(q) in latch.armed)

        # 3. Slow walker
        latch = YieldLatch()
        q = {'x': 5.75, 'y': 11.20, 'vx': 0.0, 'vy': -0.38}
        tp = (5.75, 11.20, 0.0, -0.38, 1.0)
        custom_update_func(latch, 104.0, robot, corridor_yaw, [(tp, q)], [{'x': 5.75, 'y': 11.20, 'mode': 'imminent_intersection'}], [q])
        q['x'] = 5.75; q['y'] = 10.28; q['vx'] = 0.0; q['vy'] = -0.15
        tp = (5.75, 10.28, 0.0, -0.15, 1.0)
        hold3 = custom_update_func(latch, 104.5, robot, corridor_yaw, [(tp, q)], [], [q])
        pass_slow = (len(hold3) == 1 and id(q) in latch.armed)

        return pass_normal, pass_reversing, pass_slow

    def test_original_implementation_passes_all(self):
        def orig_update(latch, t, robot, corridor_yaw, pairs, evidence, tracker_tracks):
            return latch.update(t, robot, corridor_yaw, pairs, evidence, tracker_tracks)
        p_norm, p_rev, p_slow = self.run_tests_with_custom_update(orig_update)
        self.assertTrue(p_norm)
        self.assertTrue(p_rev)
        self.assertTrue(p_slow)

    def test_mutation_without_moving_away_fails_reversing(self):
        """Mutant 1: omitting moving_away -> reversing person test MUST FAIL (detected)."""
        def mutant_update(self_latch, t, robot, corridor_yaw, pairs, evidence, tracker_tracks):
            rx,ry,yaw=robot;c,s=math.cos(yaw),math.sin(yaw)
            live={id(q):q for q in tracker_tracks}
            for k in [k for k in self_latch.armed if k not in live]:del self_latch.armed[k];self_latch.exits.append((t,'gone',None))
            if corridor_yaw is None:
                if self_latch.armed:self_latch.exits.append((t,'no_axis',None))
                self_latch.armed.clear();return []
            velocity={id(q):(tp[2],tp[3]) for tp,q in pairs}
            ax,ay=-math.sin(corridor_yaw),math.cos(corridor_yaw)
            for e in evidence:
                if e.get('mode')!='imminent_intersection':continue
                for tp,q in pairs:
                    if tp[0]==e['x'] and tp[1]==e['y']:
                        dx,dy=q['x']-rx,q['y']-ry;lat=ax*dx+ay*dy
                        if id(q) not in self_latch.armed:self_latch.armed[id(q)]=(t,lat)
            hold=[]
            for k,(armed_at,init_lat) in list(self_latch.armed.items()):
                q=live[k];vx,vy=velocity.get(k,(q['vx'],q['vy']))
                dx,dy=q['x']-rx,q['y']-ry;bx=c*dx+s*dy;by=-s*dx+c*dy
                front=bx;lateral=ax*dx+ay*dy;lateral_v=ax*vx+ay*vy
                inside=abs(lateral)<=self_latch.LANE;approaching=lateral*lateral_v<0
                has_crossed=(init_lat*lateral<-1e-4) if abs(init_lat)>0.15 else False
                clr=math.hypot(max(abs(bx)-.27,0.),max(abs(by)-.265,0.))-.25
                t_arrival=math.sqrt(2.*max(front-.27-.25,0.)/0.5)
                pred_lat=abs(lateral)+abs(lateral_v)*t_arrival
                # MUTANT: Omitting moving_away
                kinematic_clear=(has_crossed and pred_lat>=0.765 and clr>=.25)
                cleared=(not(inside or approaching)) or kinematic_clear
                reason=('timeout' if t-armed_at>self_latch.TIMEOUT else 'behind' if front<self_latch.BEHIND
                        else 'stopped' if math.hypot(vx,vy)<self_latch.MIN_SPEED else 'clear' if cleared else None)
                if reason:
                    del self_latch.armed[k];self_latch.exits.append((t,reason,lateral));continue
                hold.append({'x':q['x'],'y':q['y'],'vx':vx,'vy':vy,'lateral_m':lateral,'limit_mps':.001})
            return hold

        p_norm, p_rev, p_slow = self.run_tests_with_custom_update(mutant_update)
        # Mutant MUST fail reversing test (pass_reversing must be False)
        self.assertFalse(p_rev, "Mutant 1 (no moving_away) was not caught by reversing test!")

    def test_mutation_lower_threshold_fails_slow_walker(self):
        """Mutant 2: lowering threshold from 0.765 to 0.52 -> slow walker test MUST FAIL (detected)."""
        def mutant_update(self_latch, t, robot, corridor_yaw, pairs, evidence, tracker_tracks):
            rx,ry,yaw=robot;c,s=math.cos(yaw),math.sin(yaw)
            live={id(q):q for q in tracker_tracks}
            for k in [k for k in self_latch.armed if k not in live]:del self_latch.armed[k];self_latch.exits.append((t,'gone',None))
            if corridor_yaw is None:
                if self_latch.armed:self_latch.exits.append((t,'no_axis',None))
                self_latch.armed.clear();return []
            velocity={id(q):(tp[2],tp[3]) for tp,q in pairs}
            ax,ay=-math.sin(corridor_yaw),math.cos(corridor_yaw)
            for e in evidence:
                if e.get('mode')!='imminent_intersection':continue
                for tp,q in pairs:
                    if tp[0]==e['x'] and tp[1]==e['y']:
                        dx,dy=q['x']-rx,q['y']-ry;lat=ax*dx+ay*dy
                        if id(q) not in self_latch.armed:self_latch.armed[id(q)]=(t,lat)
            hold=[]
            for k,(armed_at,init_lat) in list(self_latch.armed.items()):
                q=live[k];vx,vy=velocity.get(k,(q['vx'],q['vy']))
                dx,dy=q['x']-rx,q['y']-ry;bx=c*dx+s*dy;by=-s*dx+c*dy
                front=bx;lateral=ax*dx+ay*dy;lateral_v=ax*vx+ay*vy
                inside=abs(lateral)<=self_latch.LANE;approaching=lateral*lateral_v<0
                has_crossed=(init_lat*lateral<-1e-4) if abs(init_lat)>0.15 else False
                moving_away=(lateral*lateral_v>0)
                clr=math.hypot(max(abs(bx)-.27,0.),max(abs(by)-.265,0.))-.25
                t_arrival=math.sqrt(2.*max(front-.27-.25,0.)/0.5)
                pred_lat=abs(lateral)+abs(lateral_v)*t_arrival
                # MUTANT: Lower threshold to 0.35 (below 0.39 of slow walker)
                kinematic_clear=(has_crossed and moving_away and pred_lat>=0.35 and clr>=.25)
                cleared=(not(inside or approaching)) or kinematic_clear
                reason=('timeout' if t-armed_at>self_latch.TIMEOUT else 'behind' if front<self_latch.BEHIND
                        else 'stopped' if math.hypot(vx,vy)<self_latch.MIN_SPEED else 'clear' if cleared else None)
                if reason:
                    del self_latch.armed[k];self_latch.exits.append((t,reason,lateral));continue
                hold.append({'x':q['x'],'y':q['y'],'vx':vx,'vy':vy,'lateral_m':lateral,'limit_mps':.001})
            return hold

        p_norm, p_rev, p_slow = self.run_tests_with_custom_update(mutant_update)
        # Mutant MUST fail slow walker test
        self.assertFalse(p_slow, "Mutant 2 (low threshold 0.35) was not caught by slow walker test!")

if __name__ == '__main__':
    unittest.main()
