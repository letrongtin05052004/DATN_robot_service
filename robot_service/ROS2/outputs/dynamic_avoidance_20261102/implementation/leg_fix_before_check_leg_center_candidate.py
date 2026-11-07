#!/usr/bin/env python3
"""Offline regression checks for leg center candidate."""
import math
import sys
import importlib.util
from collections import deque

CANDIDATE_PATH = "outputs/dynamic_avoidance_20261102/implementation/leg_center_candidate.py"

def load_candidate():
    spec = importlib.util.spec_from_file_location("candidate", CANDIDATE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def test_api_signatures_and_types():
    cand = load_candidate()
    pts = [(1.0, 0.0), (1.05, 0.0), (1.1, 0.0)]
    meta = {}
    # Must accept meta keyword argument without error
    res = cand.clusters(pts, origin=(0., 0.), meta=meta)
    assert isinstance(res, list), "clusters must return list"

    tracker = cand.Tracker()
    tracks = tracker.update(0.0, [(1.0, 0.0)], meta=meta)
    assert isinstance(tracks, list), "Tracker.update must return list"
    if tracks:
        assert len(tracks[0]) == 5, "track tuple must have 5 elements (x,y,vx,vy,age)"

def test_old_api_compatibility():
    cand = load_candidate()
    pts = [(1.0, 0.0), (1.05, 0.0), (1.1, 0.0)]
    # Calling clusters without meta
    res = cand.clusters(pts)
    assert isinstance(res, list)

    # Calling Tracker.update without meta
    tracker = cand.Tracker()
    tracks = tracker.update(0.0, [(1.0, 0.0)])
    assert isinstance(tracks, list)
    if tracks:
        assert len(tracks[0]) == 5

def test_metadata_generation():
    cand = load_candidate()
    # Construct artificial points for two small leg surfaces
    # Leg 1 around (2.0, -0.1), Leg 2 around (2.0, 0.1)
    pts = []
    r = 0.067
    for ang in [-0.5, 0.0, 0.5]:
        pts.append((2.0 + r * math.cos(ang), -0.1 + r * math.sin(ang)))
    for ang in [-0.5, 0.0, 0.5]:
        pts.append((2.0 + r * math.cos(ang), 0.1 + r * math.sin(ang)))

    meta = {}
    centers = cand.clusters(pts, origin=(0., 0.), meta=meta)
    # Check that meta keys match returned centers
    for c in centers:
        assert c in meta, f"Center {c} missing from metadata"

def test_fast_1_2_alternating_pair_single():
    cand = load_candidate()
    tracker = cand.Tracker()
    # Person walks forward along X at 1.2 m/s, lateral Y = 0.
    # Legs at Y = +0.10 and Y = -0.10 (offset +/-0.10 <= 0.16).
    t = 0.0
    dt = 0.05
    # First frame: new track pair (t=0)
    meta0 = {(0.0, 0.0): ((0.0, -0.10), (0.0, 0.10))}
    tr = tracker.update(t, [(0.0, 0.0)], meta=meta0)
    assert len(tr) == 1

    # Second frame: matched pair (t=0.05, x=0.06) -> stores pair offsets!
    t += dt
    meta1 = {(0.06, 0.0): ((0.06, -0.10), (0.06, 0.10))}
    tr = tracker.update(t, [(0.06, 0.0)], meta=meta1)

    # Third frame: matched pair (t=0.10, x=0.12)
    t += dt
    meta2 = {(0.12, 0.0): ((0.12, -0.10), (0.12, 0.10))}
    tr = tracker.update(t, [(0.12, 0.0)], meta=meta2)

    # Warm up track velocity for a few frames
    for i in range(3, 8):
        t += dt
        x = i * 0.06
        meta = {(x, 0.0): ((x, -0.10), (x, 0.10))}
        tr = tracker.update(t, [(x, 0.0)], meta=meta)

    # Now single leg alternating frames!
    # Frame 8: only leg at Y = +0.10 is visible
    t += dt
    x_leg = 8 * 0.06
    raw_center = (x_leg, 0.10)
    meta_single1 = {raw_center: ((x_leg, 0.10),)}
    tr = tracker.update(t, [raw_center], meta=meta_single1)
    assert len(tr) == 1
    # Compensated Y center should be close to 0.0, NOT 0.10!
    assert abs(tr[0][1] - 0.0) < 0.03, f"Single leg 1 Y not compensated: {tr[0][1]}"

    # Frame 9: only leg at Y = -0.10 is visible
    t += dt
    x_leg = 9 * 0.06
    raw_center = (x_leg, -0.10)
    meta_single2 = {raw_center: ((x_leg, -0.10),)}
    tr = tracker.update(t, [raw_center], meta=meta_single2)
    assert len(tr) == 1
    # Compensated Y center should be close to 0.0, NOT -0.10!
    assert abs(tr[0][1] - 0.0) < 0.03, f"Single leg 2 Y not compensated: {tr[0][1]}"

def test_slow_0_16_not_flattened():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    for i in range(12):
        t += dt
        x = i * 0.16 * dt
        meta = {(x, 0.0): ((x, -0.08), (x, 0.08))}
        tr = tracker.update(t, [(x, 0.0)], meta=meta)
    assert len(tr) == 1
    vx = tr[0][2]
    assert vx > 0.06, f"Slow speed 0.16 m/s got flattened to {vx}"

def test_walk_stop():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    # Walk at 0.5 m/s
    for i in range(10):
        t += dt
        x = i * 0.5 * dt
        meta = {(x, 0.0): ((x, -0.10), (x, 0.10))}
        tr = tracker.update(t, [(x, 0.0)], meta=meta)

    # Stop at x_stop
    x_stop = 10 * 0.5 * dt
    # One pair at stop
    t += dt
    meta = {(x_stop, 0.0): ((x_stop, -0.10), (x_stop, 0.10))}
    tr = tracker.update(t, [(x_stop, 0.0)], meta=meta)

    # Now stopped, single leg at Y = +0.10
    t += dt
    raw_center = (x_stop, 0.10)
    meta_single = {raw_center: ((x_stop, 0.10),)}
    tr = tracker.update(t, [raw_center], meta=meta_single)
    assert len(tr) == 1
    # Compensated center should stay near 0.0
    assert abs(tr[0][1] - 0.0) < 0.03, f"Walk-stop single leg jump: {tr[0][1]}"

def test_same_axis_crossing_gt_0_18():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    # Crossing with vy = 0.30 m/s > 0.18 threshold
    for i in range(12):
        t += dt
        y = i * 0.30 * dt
        meta = {(0.0, y): ((-0.08, y), (0.08, y))}
        tr = tracker.update(t, [(0.0, y)], meta=meta)
    assert len(tr) == 1
    vy = tr[0][3]
    assert vy > 0.18, f"Transverse crossing speed {vy} fell below 0.18 veto threshold"

def test_v_sign():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    # Moving in negative x direction
    for i in range(12):
        t += dt
        x = -i * 0.5 * dt
        meta = {(x, 0.0): ((x, -0.08), (x, 0.08))}
        tr = tracker.update(t, [(x, 0.0)], meta=meta)
    assert len(tr) == 1
    assert tr[0][2] < -0.2, f"Expected negative vx, got {tr[0][2]}"

def test_birth_count():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    # Track should maintain single birth (born = 0.05)
    for i in range(15):
        t += dt
        x = i * 0.5 * dt
        if i % 2 == 0:
            meta = {(x, 0.0): ((x, -0.10), (x, 0.10))}
            tr = tracker.update(t, [(x, 0.0)], meta=meta)
        else:
            raw_c = (x, 0.10)
            meta = {raw_c: ((x, 0.10),)}
            tr = tracker.update(t, [raw_c], meta=meta)
        assert len(tr) == 1, f"Frame {i} had {len(tr)} tracks instead of 1"
    # Age should be approx 15 * 0.05 = 0.75
    assert tr[0][4] > 0.65, f"Track age reset unexpectedly: {tr[0][4]}"

def test_new_single_unchanged():
    cand = load_candidate()
    tracker = cand.Tracker()
    raw = (1.5, 0.2)
    meta = {raw: ((1.5, 0.2),)}
    tr = tracker.update(0.0, [raw], meta=meta)
    assert len(tr) == 1
    # Brand new track with single leg has no prior pair -> raw fallback
    assert tr[0][0] == 1.5 and tr[0][1] == 0.2

def test_ambiguous_raw():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    # Establish pair with symmetric offsets (+0.10, -0.10)
    meta0 = {(0.0, 0.0): ((0.0, -0.10), (0.0, 0.10))}
    tracker.update(t, [(0.0, 0.0)], meta=meta0)
    t += 0.05
    meta1 = {(0.02, 0.0): ((0.02, -0.10), (0.02, 0.10))}
    tracker.update(t, [(0.02, 0.0)], meta=meta1)

    # Next frame: raw observation is centered at (0.04, 0.0)
    # Distance to (0.04, 0.10) is 0.10, distance to (0.04, -0.10) is 0.10
    # Gap is 0.0 <= 0.05 -> ambiguous identity -> fallback to raw
    t += 0.05
    raw = (0.04, 0.0)
    meta_amb = {raw: ((0.04, 0.0),)}
    tr = tracker.update(t, [raw], meta=meta_amb)
    assert tr[0][0] == 0.04 and tr[0][1] == 0.0

def test_expired_future_rewind():
    cand = load_candidate()
    tracker = cand.Tracker()
    # Establish track
    t = 1.0
    meta0 = {(0.0, 0.0): ((0.0, -0.10), (0.0, 0.10))}
    tracker.update(t, [(0.0, 0.0)], meta=meta0)
    t = 1.05
    meta1 = {(0.02, 0.0): ((0.02, -0.10), (0.02, 0.10))}
    tracker.update(t, [(0.02, 0.0)], meta=meta1)

    # Expired pair age > 0.4s: single leg at t=1.50 (dt = 0.45s)
    # Tracker retention gate drops track if t - last > 0.4, but if we feed observations:
    # Let's feed intermediate raw cluster without pair at t=1.20, 1.35
    t = 1.20
    tracker.update(t, [(0.08, 0.0)])
    t = 1.35
    tracker.update(t, [(0.14, 0.0)])
    # Now at t=1.50, pair is expired (1.50 - 1.05 = 0.45 > 0.40)
    t = 1.50
    raw = (0.20, 0.10)
    meta_single = {raw: ((0.20, 0.10),)}
    tr = tracker.update(t, [raw], meta=meta_single)
    # Expired pair cannot be used -> falls back to raw center
    assert tr[0][1] == 0.10, f"Expected raw fallback for expired pair, got Y={tr[0][1]}"

    # Rewind: t < last_time resets tracker
    tr_rewind = tracker.update(1.0, [(0.0, 0.0)])
    assert tr_rewind[0][4] == 0.0, "Rewind must reset track"

    # Gap > 1.0s resets tracker
    tr_gap = tracker.update(3.0, [(0.0, 0.0)])
    assert tr_gap[0][4] == 0.0, "Gap > 1s must reset tracker"

def test_malformed_finite_oversized_offset_raw():
    cand = load_candidate()
    tracker = cand.Tracker()
    # Establish track
    tracker.update(0.0, [(0.0, 0.0)])
    tracker.update(0.05, [(0.02, 0.0)])

    # 1. Malformed metadata: NaN
    meta_nan = {(0.04, 0.0): ((float('nan'), 0.0), (0.04, 0.10))}
    tr = tracker.update(0.10, [(0.04, 0.0)], meta=meta_nan)
    assert tr[0][0] == 0.04, "NaN in meta must fallback to raw"

    # 2. Oversized offset > 0.16: legs 0.40m apart -> offset 0.20m > 0.16m
    meta_oversized = {(0.06, 0.0): ((0.06, -0.20), (0.06, 0.20))}
    tr = tracker.update(0.15, [(0.06, 0.0)], meta=meta_oversized)
    # Should not store oversized offset as valid pair
    # Test by presenting single leg next:
    raw = (0.08, 0.10)
    meta_single = {raw: ((0.08, 0.10),)}
    tr = tracker.update(0.20, [raw], meta=meta_single)
    # Should fall back to raw because oversized pair was rejected
    assert tr[0][1] == 0.10, "Single leg used rejected oversized pair offset"

def test_two_people_45_apart_no_birth_drop():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    for i in range(10):
        t += dt
        x = i * 0.5 * dt
        # Person A at y=0.0, Person B at y=0.45
        c_a = (x, 0.0)
        c_b = (x, 0.45)
        meta = {
            c_a: ((x, -0.08), (x, 0.08)),
            c_b: ((x, 0.37), (x, 0.53)),
        }
        tr = tracker.update(t, [c_a, c_b], meta=meta)
        assert len(tr) == 2, f"Frame {i}: expected 2 tracks, got {len(tr)}"

def test_input_sort_metadata_alignment_and_conflict():
    cand = load_candidate()
    tracker = cand.Tracker()
    # Establish tracks for A and B
    tracker.update(0.0, [(0.0, 0.0), (0.0, 1.0)])
    tracker.update(0.05, [(0.02, 0.0), (0.02, 1.0)])

    # Present centers in reverse order
    c_b = (0.04, 1.0)
    c_a = (0.04, 0.0)
    meta = {
        c_a: ((0.04, -0.10), (0.04, 0.10)),
        c_b: ((0.04, 0.90), (0.04, 1.10)),
    }
    # Tracker sorts centers by residual; metadata keyed by exact center tuple must align
    tr = tracker.update(0.10, [c_b, c_a], meta=meta)
    assert len(tr) == 2

    # Conflicting metadata test
    # If same center key has conflicting metadata, clusters/tracker falls back to raw
    meta_conflict = {
        (0.06, 0.0): None  # Marked conflicting/None
    }
    tr = tracker.update(0.15, [(0.06, 0.0)], meta=meta_conflict)
    assert tr[0][0] == 0.06

def test_sudden_90deg_gait_change_ambiguous_raw():
    cand = load_candidate()
    tracker = cand.Tracker()
    # Walking forward along X
    tracker.update(0.0, [(0.0, 0.0)])
    meta_pair = {(0.05, 0.0): ((0.05, -0.10), (0.05, 0.10))}
    tracker.update(0.05, [(0.05, 0.0)], meta=meta_pair)

    # Sudden 90 deg change: single leg is placed at (0.10, 0.0)
    # The two stored offsets (+0.10 Y, -0.10 Y) give predicted leg positions
    # (0.10, 0.10) and (0.10, -0.10).
    # Both are at distance 0.10 from raw leg (0.10, 0.0). Gap = 0.0 <= 0.05.
    raw = (0.10, 0.0)
    meta_amb = {raw: ((0.10, 0.0),)}
    tr = tracker.update(0.10, [raw], meta=meta_amb)
    # Falls back to raw center
    assert tr[0][0] == 0.10 and tr[0][1] == 0.0

def test_raw_observed_leg_inside_0_4_after_comp():
    cand = load_candidate()
    tracker = cand.Tracker()
    tracker.update(0.0, [(0.0, 0.0)])
    meta_pair = {(0.05, 0.0): ((0.05, -0.12), (0.05, 0.12))}
    tracker.update(0.05, [(0.05, 0.0)], meta=meta_pair)

    # Single leg
    raw_leg = (0.10, 0.12)
    meta_single = {raw_leg: (raw_leg,)}
    tr = tracker.update(0.10, [raw_leg], meta=meta_single)
    comp_x, comp_y = tr[0][0], tr[0][1]
    # Check raw leg return is inside 0.40m disk around compensated center
    dist = math.hypot(raw_leg[0] - comp_x, raw_leg[1] - comp_y)
    assert dist <= 0.40, f"Raw leg {raw_leg} not inside 0.4m of compensated center {(comp_x, comp_y)}"

def run_all():
    tests = [
        test_api_signatures_and_types,
        test_old_api_compatibility,
        test_metadata_generation,
        test_fast_1_2_alternating_pair_single,
        test_slow_0_16_not_flattened,
        test_walk_stop,
        test_same_axis_crossing_gt_0_18,
        test_v_sign,
        test_birth_count,
        test_new_single_unchanged,
        test_ambiguous_raw,
        test_expired_future_rewind,
        test_malformed_finite_oversized_offset_raw,
        test_two_people_45_apart_no_birth_drop,
        test_input_sort_metadata_alignment_and_conflict,
        test_sudden_90deg_gait_change_ambiguous_raw,
        test_raw_observed_leg_inside_0_4_after_comp,
    ]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS: {t.__name__}")
        except Exception as e:
            print(f"FAIL: {t.__name__}: {e}")
            failed += 1
    if failed > 0:
        print(f"\n{failed} tests failed.")
        sys.exit(1)
    else:
        print("\nAll regression tests passed.")
        sys.exit(0)

if __name__ == "__main__":
    run_all()
