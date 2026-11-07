import math
import pytest
from dynamic_speed_guard import FollowingHeadway

def test_crossing_owned_released_when_moving_along_corridor():
    hw = FollowingHeadway()
    # Robot at (0, 0), corridor along x (axis=0)
    robot = (0.0, 0.0, 0.0)
    robot_v = 0.5
    corridor_yaw = 0.0

    track = {'x': 2.0, 'y': 0.0, 'born': 0.0}
    tid = id(track)

    # 1. Body crosses corridor with transverse vy=0.3 m/s for 0.4s
    for step in range(5):
        t = step * 0.1
        pairs = [((2.0, 0.0, 0.0, 0.3, 0.5), track)]
        tracker_tracks = [track]
        hw.update(t, robot, robot_v, corridor_yaw, pairs, tracker_tracks)

    # Confirm it became crossing_owned
    assert tid in hw.crossing_owned
    assert tid not in hw.active_tracks

    # 2. Body turns and walks along corridor: vx = 0.35 m/s, vy = 0.0
    t = 0.5
    pairs = [((2.0, 0.0, 0.35, 0.0, 0.6), track)]
    tracker_tracks = [track]
    hw.update(t, robot, robot_v, corridor_yaw, pairs, tracker_tracks)

    # crossing_owned MUST be discarded because along >= 0.15 m/s
    assert tid not in hw.crossing_owned
    # And it should be armed as following
    assert tid in hw.active_tracks
    assert hw.active_tracks[tid]['state'] == 'following'

def test_crossing_owned_released_in_narrow_corridor():
    hw = FollowingHeadway()
    robot = (0.0, 0.0, 0.0)
    robot_v = 0.5
    corridor_yaw = 0.0

    track = {'x': 2.0, 'y': 0.0, 'born': 0.0}
    tid = id(track)

    # Narrow corridor free gap mock: only 0.4m free on either side
    def narrow_free_gap(px, py, axis):
        return 0.4, 0.4

    # Body steps in with transverse vy=0.3 m/s for 0.4s
    for step in range(5):
        t = step * 0.1
        pairs = [((2.0, 0.0, 0.0, 0.3, 0.5), track)]
        tracker_tracks = [track]
        hw.update(t, robot, robot_v, corridor_yaw, pairs, tracker_tracks, free_gap=narrow_free_gap)

    # In a narrow corridor without passing gap, crossing_owned is discarded immediately!
    assert tid not in hw.crossing_owned

    # When body finishes stepping in and stops (transverse <= CROSSING_V)
    t = 0.5
    pairs = [((2.0, 0.0, 0.0, 0.0, 0.6), track)]
    tracker_tracks = [track]
    hw.update(t, robot, robot_v, corridor_yaw, pairs, tracker_tracks, free_gap=narrow_free_gap)

    assert tid in hw.active_tracks
    assert hw.active_tracks[tid]['state'] in ('following', 'stopped_behind')
