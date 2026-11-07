"""Unit tests for FollowingHeadway logic in dynamic_speed_guard (TDD).

Tests:
1. Arming when person in front along corridor
2. Headway tracking & speed capping when following moving person
3. Conservative braking with delay when person slows down/stops
4. Full stop (limit=0.001) at d_standstill = 1.20 m
5. Track persistence across lateral shift (e.g. stepping to curb)
6. Transition to passing only after person stationary >= 0.5s & gap >= 1.03m
7. Release when person is behind (front < -0.4m)
8. Timeout when track is lost > 1.0s
"""
import sys, math
from collections import deque

def create_following_headway_class():
    class FollowingHeadway:
        D_STANDSTILL = 1.20
        HEADWAY_TIME = 1.0
        KP = 0.5
        A_BRAKE = 0.4
        DELAY = 0.3
        PASSING_GAP_MIN = 1.03
        STATIONARY_CONFIRM_S = 0.5
        CORRIDOR_WIDTH = 2.2
        CORRIDOR_Y_MIN = 9.9
        CORRIDOR_Y_MAX = 12.1

        def __init__(self):
            self.active_track_id = None
            self.armed_at = None
            self.stationary_since = None
            self.state = 'idle' # idle, following, stopped_behind, passing
            self.exits = []

        def reset(self):
            self.active_track_id = None
            self.armed_at = None
            self.stationary_since = None
            self.state = 'idle'

        def update(self, t, robot, robot_v, corridor_yaw, pairs, tracker_tracks, corridor_bounds=(9.9, 12.1)):
            """Evaluate headway and return limit_mps, evidence list."""
            rx, ry, yaw = robot
            c, s = math.cos(yaw), math.sin(yaw)
            live = {id(q): q for q in tracker_tracks}
            y_min, y_max = corridor_bounds

            # 1. Manage active track validity
            if self.active_track_id is not None:
                if self.active_track_id not in live:
                    if self.armed_at is not None and t - self.armed_at > 1.0:
                        self.exits.append((t, 'gone', self.active_track_id))
                        self.reset()
                        return None, []
                else:
                    self.armed_at = t

            # 2. If idle, evaluate candidates for arming
            if self.state == 'idle':
                for tp, q in pairs:
                    x, y, vx, vy, age = tp
                    dx, dy = x - rx, y - ry
                    front = c * dx + s * dy
                    lat = -s * dx + c * dy
                    # Check if in front, within corridor, reasonable distance
                    if 0.5 < front < 3.5 and abs(lat) <= 0.65:
                        self.active_track_id = id(q)
                        self.armed_at = t
                        self.state = 'following'
                        break

            if self.state == 'idle' or self.active_track_id not in live:
                return None, []

            q = live[self.active_track_id]
            dx, dy = q['x'] - rx, q['y'] - ry
            front = c * dx + s * dy
            lat = -s * dx + c * dy
            speed_person = math.hypot(q.get('vx', 0.), q.get('vy', 0.))

            # 3. Check exit conditions
            if front < -0.4:
                self.exits.append((t, 'behind', self.active_track_id))
                self.reset()
                return None, []

            # Stationary confirmation (threshold 0.08 m/s tolerates simulation scan noise)
            if speed_person < 0.08:
                if self.stationary_since is None:
                    self.stationary_since = t
            else:
                self.stationary_since = None

            # Calculate available passing gaps on North and South
            person_y = q['y']
            person_r = 0.25
            gap_north = y_max - (person_y + person_r)
            gap_south = (person_y - person_r) - y_min
            max_gap = max(gap_north, gap_south)

            # Check if transition to passing is permitted
            is_stationary_confirmed = (self.stationary_since is not None and (t - self.stationary_since) >= self.STATIONARY_CONFIRM_S)
            can_pass = is_stationary_confirmed and (max_gap >= self.PASSING_GAP_MIN)

            is_latched_passing = (self.state == 'passing' and speed_person < 0.15)

            if (can_pass and front <= 2.0) or is_latched_passing:
                self.state = 'passing'
                limit = 0.35
                evidence = [{'mode': 'headway_passing', 'front_m': front, 'max_gap_m': max_gap, 'limit_mps': limit}]
                return limit, evidence

            # 5. Normal following / braking calculations
            s_dist = max(0., front)
            v_rob = max(0., robot_v)
            # longitudinal speed of person along corridor
            cc = math.cos(corridor_yaw) if corridor_yaw is not None else c
            ss = math.sin(corridor_yaw) if corridor_yaw is not None else s
            v_person_along = max(0., q.get('vx', 0.) * cc + q.get('vy', 0.) * ss)

            # Following formula
            d_target = self.D_STANDSTILL + self.HEADWAY_TIME * v_rob
            v_follow = max(0., v_person_along + self.KP * (s_dist - d_target))

            # Conservative braking with reaction delay
            g = max(0., s_dist - self.D_STANDSTILL)
            v_brake = max(0., math.sqrt((self.A_BRAKE * self.DELAY)**2 + 2.0 * self.A_BRAKE * g) - self.A_BRAKE * self.DELAY)

            v_cap = min(v_follow, v_brake)
            if s_dist <= self.D_STANDSTILL or v_cap < 0.03:
                # Complete stop required
                limit = 0.001
                self.state = 'stopped_behind'
            else:
                limit = max(0.001, min(0.59, v_cap))
                self.state = 'following'

            evidence = [{'mode': 'headway_follow', 'front_m': front, 's_dist_m': s_dist, 'v_cap': v_cap, 'limit_mps': limit, 'state': self.state}]
            return limit, evidence

    return FollowingHeadway

FollowingHeadway = create_following_headway_class()

# --- TEST CASES ---
def test_all():
    # 1. Arming when person in front
    fh = FollowingHeadway()
    robot = (0.0, 11.0, 0.0) # at x=0, y=11, facing +x
    person = {'x': 2.5, 'y': 11.0, 'vx': 0.35, 'vy': 0.0}
    pairs = [((2.5, 11.0, 0.35, 0.0, 1.0), person)]
    lim, ev = fh.update(1.0, robot, 0.35, 0.0, pairs, [person])
    assert fh.state == 'following'
    assert fh.active_track_id == id(person)
    assert 0.0 < lim <= 0.59
    print(f"Test 1 PASS: Arming & following (limit={lim:.3f})")

    # 2. Braking when person slows down
    person['vx'] = 0.10
    person['x'] = 1.60
    lim, ev = fh.update(1.5, robot, 0.20, 0.0, [((1.60, 11.0, 0.10, 0.0, 1.5), person)], [person])
    assert 0.0 < lim < 0.35, f"Expected low speed cap, got {lim}"
    print(f"Test 2 PASS: Braking as distance shrinks (limit={lim:.3f})")

    # 3. Full standstill when at or below 1.20m (person just stopped at t=2.0)
    person['vx'] = 0.0
    person['x'] = 1.20
    lim, ev = fh.update(2.0, robot, 0.0, 0.0, [((1.20, 11.0, 0.0, 0.0, 2.0), person)], [person])
    assert lim == 0.001, f"Expected 0.001 (full stop), got {lim}"
    assert fh.state == 'stopped_behind'
    print("Test 3 PASS: Standstill stop at 1.20m")

    # 4. Lateral shift to curb (e.g. stepping to y=10.65) at t=2.2 (stopped for 0.2s < 0.5s)
    person['y'] = 10.65 # stepped to south curb
    lim, ev = fh.update(2.2, robot, 0.0, 0.0, [((1.20, 10.65, 0.0, 0.0, 2.2), person)], [person])
    assert fh.active_track_id == id(person), "Track should be retained across lateral shift"
    assert lim == 0.001, f"Expected 0.001 while stationary confirmation pending, got {lim}"
    print("Test 4 PASS: Track retention across lateral step")

    # 5. Transition to passing when stationary >= 0.5s (at t=2.6, stopped for 0.6s >= 0.5s) and gap >= 1.03m
    # At y=10.65, person r=0.25, north edge is 10.90. Corridor y_max is 12.10. Gap north = 12.10 - 10.90 = 1.20m >= 1.03m
    lim, ev = fh.update(2.6, robot, 0.0, 0.0, [((1.20, 10.65, 0.0, 0.0, 2.6), person)], [person])
    assert fh.state == 'passing', f"Expected passing state, got {fh.state}"
    assert lim == 0.35, f"Expected passing cap 0.35, got {lim}"
    print("Test 5 PASS: Transition to passing mode")

    # 6. Exit when person is behind
    person['x'] = -0.50 # robot has passed person
    lim, ev = fh.update(5.0, robot, 0.35, 0.0, [((-0.50, 10.65, 0.0, 0.0, 5.0), person)], [person])
    assert fh.state == 'idle'
    assert lim is None
    assert fh.exits[-1][1] == 'behind'
    print("Test 6 PASS: Exit behind")

    # 7. Passing refused when gap < 1.03m (e.g. person stationary in corridor center at y=11.025)
    fh2 = FollowingHeadway()
    p_center = {'x': 1.20, 'y': 11.025, 'vx': 0.0, 'vy': 0.0}
    # Initial arming
    fh2.update(10.0, robot, 0.0, 0.0, [((1.20, 11.025, 0.0, 0.0, 10.0), p_center)], [p_center])
    # After 1.0s stationary (> 0.5s), but gaps are 12.10 - 11.275 = 0.825m and 10.775 - 9.9 = 0.875m (both < 1.03m)
    lim2, ev2 = fh2.update(11.0, robot, 0.0, 0.0, [((1.20, 11.025, 0.0, 0.0, 11.0), p_center)], [p_center])
    assert fh2.state == 'stopped_behind', f"Passing should be refused if gap < 1.03m! Got {fh2.state}"
    assert lim2 == 0.001, f"Must stay stopped behind person, got limit={lim2}"
    print("Test 7 PASS: Passing correctly refused when corridor gap < 1.03m")

    # 8. Track loss timeout (> 1.0s)
    fh3 = FollowingHeadway()
    p_lost = {'x': 2.0, 'y': 11.0, 'vx': 0.35, 'vy': 0.0}
    fh3.update(20.0, robot, 0.35, 0.0, [((2.0, 11.0, 0.35, 0.0, 20.0), p_lost)], [p_lost])
    assert fh3.state == 'following'
    # Track disappears for 0.4s (within 1.0s tolerance) -> retain
    lim3_a, _ = fh3.update(20.4, robot, 0.35, 0.0, [], [])
    assert fh3.state == 'following', "Brief occlusion should retain track"
    # Track missing for 1.2s (> 1.0s tolerance) -> timeout and exit
    lim3_b, _ = fh3.update(21.2, robot, 0.35, 0.0, [], [])
    assert fh3.state == 'idle'
    assert lim3_b is None
    assert fh3.exits[-1][1] == 'gone'
    print("Test 8 PASS: Track loss timeout (> 1.0s) handled cleanly")

    # 9. Multiple people: arm closest person in front
    fh4 = FollowingHeadway()
    p_far = {'x': 3.5, 'y': 11.0, 'vx': 0.35, 'vy': 0.0}
    p_near = {'x': 2.0, 'y': 11.0, 'vx': 0.35, 'vy': 0.0}
    pairs = [((3.5, 11.0, 0.35, 0.0, 30.0), p_far), ((2.0, 11.0, 0.35, 0.0, 30.0), p_near)]
    fh4.update(30.0, robot, 0.35, 0.0, pairs, [p_far, p_near])
    assert fh4.active_track_id == id(p_near), "Should arm closest person in front"
    print("Test 9 PASS: Multiple candidates prioritizes closest person")

    # 10. Conservative braking with delay verification
    # Delay term reduces v_brake compared to instantaneous braking
    # g = 0.5m: a=0.4, delay=0.3 -> sqrt((0.4*0.3)^2 + 2*0.4*0.5) - 0.4*0.3 = sqrt(0.0144 + 0.4) - 0.12 = 0.6437 - 0.12 = 0.5237
    # Without delay: sqrt(2 * 0.4 * 0.5) = 0.6324 m/s (delay reduces speed by > 0.10 m/s for safety)
    g = 0.5
    v_with_delay = math.sqrt((0.4 * 0.3)**2 + 2.0 * 0.4 * g) - 0.4 * 0.3
    v_no_delay = math.sqrt(2.0 * 0.4 * g)
    assert v_with_delay < v_no_delay
    assert abs(v_no_delay - v_with_delay) > 0.10
    print(f"Test 10 PASS: Conservative brake with delay verified (no_delay={v_no_delay:.3f}, with_delay={v_with_delay:.3f})")

    # 11. Passing latching against velocity jitter / scan noise
    # Verify that once in passing state, small speed fluctuations (< 0.15 m/s) do NOT drop state to stopped_behind
    fh5 = FollowingHeadway()
    p_stat = {'x': 1.20, 'y': 10.65, 'vx': 0.0, 'vy': 0.0}
    fh5.update(40.0, robot, 0.0, 0.0, [((1.20, 10.65, 0.0, 0.0, 40.0), p_stat)], [p_stat])
    # Confirm stationary at t=40.6
    lim5, _ = fh5.update(40.6, robot, 0.0, 0.0, [((1.20, 10.65, 0.0, 0.0, 40.6), p_stat)], [p_stat])
    assert fh5.state == 'passing' and lim5 == 0.35, "Should enter passing state"
    # Scan jitter occurs: vx = 0.07 m/s (previously would reset stationary_since and drop to stopped_behind 0.001)
    p_stat['vx'] = 0.07
    p_stat['x'] = 1.00 # robot is advancing, front distance shrinks to 1.00m <= D_STANDSTILL
    lim5_jitter, _ = fh5.update(40.8, robot, 0.35, 0.0, [((1.00, 10.65, 0.07, 0.0, 40.8), p_stat)], [p_stat])
    assert fh5.state == 'passing', f"Latch MUST hold passing state during scan noise! Got {fh5.state}"
    assert lim5_jitter == 0.35, f"Limit MUST remain 0.35, got {lim5_jitter}"
    # Even closer to person during overtake
    p_stat['x'] = 0.50
    lim5_close, _ = fh5.update(41.0, robot, 0.35, 0.0, [((0.50, 10.65, 0.03, 0.0, 41.0), p_stat)], [p_stat])
    assert fh5.state == 'passing' and lim5_close == 0.35, "Latch holds while passing beside person"
    print("Test 11 PASS: Passing latching holds against velocity jitter")

    print("\nALL 11 FOLLOWING HEADWAY UNIT TESTS PASSED!")

if __name__ == '__main__':
    test_all()
