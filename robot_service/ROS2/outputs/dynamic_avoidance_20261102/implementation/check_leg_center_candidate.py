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
    res = cand.clusters(pts)
    assert isinstance(res, list)

    tracker = cand.Tracker()
    tracks = tracker.update(0.0, [(1.0, 0.0)])
    assert isinstance(tracks, list)
    if tracks:
        assert len(tracks[0]) == 5

def test_metadata_generation():
    cand = load_candidate()
    r = 0.067
    # 1. Nonempty pair cluster: two legs spaced ~0.20m apart
    pts_pair = []
    for ang in [math.pi - 0.4, math.pi - 0.2, math.pi, math.pi + 0.2, math.pi + 0.4]:
        pts_pair.append((2.0 + r * math.cos(ang), -0.10 + r * math.sin(ang)))
    for ang in [math.pi - 0.4, math.pi - 0.2, math.pi, math.pi + 0.2, math.pi + 0.4]:
        pts_pair.append((2.0 + r * math.cos(ang), 0.10 + r * math.sin(ang)))

    meta_pair = {}
    centers_pair = cand.clusters(pts_pair, origin=(0., 0.), meta=meta_pair)
    assert len(centers_pair) == 1, f"Expected 1 pair center, got {len(centers_pair)}"
    cp = centers_pair[0]
    assert cp in meta_pair, "Pair center missing from metadata"
    assert isinstance(meta_pair[cp], tuple) and len(meta_pair[cp]) == 2, f"Expected pair tuple, got {meta_pair[cp]}"
    assert math.hypot(cp[0] - 2.0, cp[1] - 0.0) < 0.02, f"Pair center not near (2.0, 0.0): {cp}"

    # 2. Nonempty single leg cluster
    pts_single = []
    for ang in [math.pi - 0.4, math.pi - 0.2, math.pi, math.pi + 0.2, math.pi + 0.4]:
        pts_single.append((2.0 + r * math.cos(ang), -0.10 + r * math.sin(ang)))
    meta_single = {}
    centers_single = cand.clusters(pts_single, origin=(0., 0.), meta=meta_single)
    assert len(centers_single) == 1, f"Expected 1 single leg center, got {len(centers_single)}"
    cs = centers_single[0]
    assert cs in meta_single, "Single leg center missing from metadata"
    assert isinstance(meta_single[cs], tuple) and len(meta_single[cs]) == 1, f"Expected 1-tuple, got {meta_single[cs]}"

    # 3. Non-leg body object (e.g. radius ~0.22) -> meta entry must be None sentinel
    pts_body = []
    r_body = 0.22
    for ang in [math.pi - 0.3, math.pi - 0.15, math.pi, math.pi + 0.15, math.pi + 0.3]:
        pts_body.append((2.0 + r_body * math.cos(ang), r_body * math.sin(ang)))
    meta_body = {}
    centers_body = cand.clusters(pts_body, origin=(0., 0.), meta=meta_body)
    assert len(centers_body) == 1, f"Expected 1 body center, got {len(centers_body)}"
    cb = centers_body[0]
    assert cb in meta_body and meta_body[cb] is None, f"Expected None sentinel for non-leg body, got {meta_body.get(cb)}"

def test_fast_1_2_alternating_pair_single():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    # Warm up with pair frames
    for i in range(8):
        x = i * 1.2 * dt
        meta = {(x, 0.0): ((x, -0.10), (x, 0.10))}
        tr = tracker.update(t, [(x, 0.0)], meta=meta)
        t += dt

    # Single leg alternating frames
    # Frame 8: leg at +0.10 Y
    x_leg8 = 8 * 1.2 * dt
    raw8 = (x_leg8, 0.10)
    meta8 = {raw8: (raw8,)}
    tr8 = tracker.update(t, [raw8], meta=meta8)
    assert len(tr8) == 1
    # Check published compensated Y
    assert abs(tr8[0][1] - 0.0) < 0.03, f"Single leg 1 Y not compensated: {tr8[0][1]}"
    # Check explicit raw preservation
    assert 'raw' in tracker.tracks[0], "track['raw'] missing"
    assert tracker.tracks[0]['raw'] == (t, raw8[0], raw8[1]), f"track['raw'] mismatch: {tracker.tracks[0]['raw']}"
    # Check points history contains COMPENSATED center, not raw center!
    hist_pt8 = tracker.tracks[0]['points'][-1]
    assert abs(hist_pt8[2] - 0.0) < 0.03, f"Points history stored raw Y {hist_pt8[2]} instead of compensated Y"

    # Frame 9: leg at -0.10 Y
    t += dt
    x_leg9 = 9 * 1.2 * dt
    raw9 = (x_leg9, -0.10)
    meta9 = {raw9: (raw9,)}
    tr9 = tracker.update(t, [raw9], meta=meta9)
    assert len(tr9) == 1
    assert abs(tr9[0][1] - 0.0) < 0.03, f"Single leg 2 Y not compensated: {tr9[0][1]}"
    assert tracker.tracks[0]['raw'] == (t, raw9[0], raw9[1])
    hist_pt9 = tracker.tracks[0]['points'][-1]
    assert abs(hist_pt9[2] - 0.0) < 0.03, f"Points history stored raw Y {hist_pt9[2]} instead of compensated Y"

    # Continue alternating single/pair through frame 20 and verify velocity accuracy
    for i in range(10, 20):
        t += dt
        x_i = i * 1.2 * dt
        if i % 2 == 0:
            meta = {(x_i, 0.0): ((x_i, -0.10), (x_i, 0.10))}
            tr = tracker.update(t, [(x_i, 0.0)], meta=meta)
        else:
            raw_i = (x_i, 0.10)
            meta = {raw_i: (raw_i,)}
            tr = tracker.update(t, [raw_i], meta=meta)

    # Velocity must remain accurate (~1.2 m/s vx, vy near 0)
    assert abs(tr[0][2] - 1.2) < 0.20, f"Alternating pair/single vx {tr[0][2]} diverged from 1.2"
    assert abs(tr[0][3]) < 0.15, f"Alternating pair/single vy {tr[0][3]} elevated"

def test_slow_0_16_not_flattened():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    # Warm up beyond 1s OLS window (25 frames = 1.25s) with pairs
    for i in range(25):
        t += dt
        x = i * 0.16 * dt
        meta = {(x, 0.0): ((x, -0.08), (x, 0.08))}
        tr = tracker.update(t, [(x, 0.0)], meta=meta)

    # Alternate single legs and pairs for 15 frames
    for i in range(25, 40):
        t += dt
        x = i * 0.16 * dt
        if i % 2 == 0:
            raw = (x, 0.08)
            meta = {raw: (raw,)}
            tr = tracker.update(t, [raw], meta=meta)
        else:
            meta = {(x, 0.0): ((x, -0.08), (x, 0.08))}
            tr = tracker.update(t, [(x, 0.0)], meta=meta)

    assert len(tr) == 1
    vx = tr[0][2]
    vy = tr[0][3]
    y_pos = tr[0][1]
    # Required: velocity ~0.16 +/- 0.02, vy near 0, y compensated
    assert abs(vx - 0.16) <= 0.02, f"Slow speed 0.16 m/s flattened/diverged to {vx}"
    assert abs(vy) <= 0.04, f"Transverse vy elevated to {vy}"
    assert abs(y_pos - 0.0) < 0.03, f"Compensated Y jump: {y_pos}"

def test_walk_stop():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    for i in range(10):
        t += dt
        x = i * 0.5 * dt
        meta = {(x, 0.0): ((x, -0.10), (x, 0.10))}
        tr = tracker.update(t, [(x, 0.0)], meta=meta)

    x_stop = 10 * 0.5 * dt
    t += dt
    meta = {(x_stop, 0.0): ((x_stop, -0.10), (x_stop, 0.10))}
    tr = tracker.update(t, [(x_stop, 0.0)], meta=meta)

    t += dt
    raw_center = (x_stop, 0.10)
    meta_single = {raw_center: ((x_stop, 0.10),)}
    tr = tracker.update(t, [raw_center], meta=meta_single)
    assert len(tr) == 1
    assert abs(tr[0][1] - 0.0) < 0.03, f"Walk-stop single leg jump: {tr[0][1]}"
    assert abs(tracker.tracks[0]['points'][-1][2] - 0.0) < 0.03, "History not compensated on walk-stop"

def test_same_axis_crossing_gt_0_18():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    # Transverse motion at vy = 0.25 m/s > 0.18 threshold
    for i in range(20):
        t += dt
        y = i * 0.25 * dt
        meta = {(0.0, y): ((-0.08, y), (0.08, y))}
        tr = tracker.update(t, [(0.0, y)], meta=meta)

    # Exercise single leg compensation after pair warmup
    t += dt
    y = 20 * 0.25 * dt
    raw = (0.08, y)
    meta_s = {raw: (raw,)}
    tr = tracker.update(t, [raw], meta=meta_s)

    assert len(tr) == 1
    vy = tr[0][3]
    comp_x = tr[0][0]
    # Crossing speed must remain > 0.18 and near known 0.25 m/s
    assert vy > 0.18, f"Transverse crossing speed {vy} fell below 0.18 threshold"
    assert abs(vy - 0.25) <= 0.05, f"Transverse crossing speed {vy} not near 0.25"
    assert abs(comp_x - 0.0) < 0.03, f"Compensated center X {comp_x} jumped"
    assert abs(tracker.tracks[0]['points'][-1][1] - 0.0) < 0.03, "Compensated history X not stored"

def test_v_sign():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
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
    assert tr[0][4] > 0.65, f"Track age reset unexpectedly: {tr[0][4]}"

def test_new_single_unchanged():
    cand = load_candidate()
    tracker = cand.Tracker()
    raw = (1.5, 0.2)
    meta = {raw: ((1.5, 0.2),)}
    tr = tracker.update(0.0, [raw], meta=meta)
    assert len(tr) == 1
    assert tr[0][0] == 1.5 and tr[0][1] == 0.2
    assert tracker.tracks[0]['raw'] == (0.0, 1.5, 0.2)
    assert tracker.tracks[0]['points'][-1][1:] == (1.5, 0.2)

def test_ambiguous_raw():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    meta0 = {(0.0, 0.0): ((0.0, -0.10), (0.0, 0.10))}
    tracker.update(t, [(0.0, 0.0)], meta=meta0)
    t += 0.05
    meta1 = {(0.02, 0.0): ((0.02, -0.10), (0.02, 0.10))}
    tracker.update(t, [(0.02, 0.0)], meta=meta1)

    # Equidistant raw center: gap 0.0 <= 0.05 -> raw fallback
    t += 0.05
    raw = (0.04, 0.0)
    meta_amb = {raw: ((0.04, 0.0),)}
    tr = tracker.update(t, [raw], meta=meta_amb)
    assert tr[0][0] == 0.04 and tr[0][1] == 0.0
    assert tracker.tracks[0]['raw'] == (t, 0.04, 0.0)
    assert tracker.tracks[0]['points'][-1][1:] == (0.04, 0.0)

def test_expired_future_rewind():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 1.0
    meta0 = {(0.0, 0.0): ((0.0, -0.10), (0.0, 0.10))}
    tracker.update(t, [(0.0, 0.0)], meta=meta0)
    t = 1.05
    meta1 = {(0.02, 0.0): ((0.02, -0.10), (0.02, 0.10))}
    tracker.update(t, [(0.02, 0.0)], meta=meta1)

    # 1. Future pair timestamp: inject future pair memory (p_t = 2.0 > t = 1.10)
    tracker.tracks[0]['pair'] = (2.0, (0.0, -0.10), (0.0, 0.10))
    t = 1.10
    raw_fut = (0.04, 0.10)
    meta_fut = {raw_fut: (raw_fut,)}
    tr = tracker.update(t, [raw_fut], meta=meta_fut)
    # Must fallback to raw because pair timestamp is in the future!
    assert tr[0][1] == 0.10, f"Future pair was used instead of raw fallback: Y={tr[0][1]}"
    assert tracker.tracks[0]['raw'] == (t, 0.04, 0.10)

    # 2. Expired pair age > 0.4s
    t = 1.20
    tracker.update(t, [(0.08, 0.0)])
    t = 1.35
    tracker.update(t, [(0.14, 0.0)])
    # Reset valid pair to t=1.05 (age = 1.50 - 1.05 = 0.45 > 0.40)
    tracker.tracks[0]['pair'] = (1.05, (0.0, -0.10), (0.0, 0.10))
    t = 1.50
    raw_exp = (0.20, 0.10)
    meta_exp = {raw_exp: (raw_exp,)}
    tr = tracker.update(t, [raw_exp], meta=meta_exp)
    assert tr[0][1] == 0.10, f"Expected raw fallback for expired pair, got Y={tr[0][1]}"

    # 3. Rewind: t < last_time resets tracker
    tr_rewind = tracker.update(1.0, [(0.0, 0.0)])
    assert tr_rewind[0][4] == 0.0, "Rewind must reset track"

    # 4. Gap > 1.0s resets tracker
    tr_gap = tracker.update(3.0, [(0.0, 0.0)])
    assert tr_gap[0][4] == 0.0, "Gap > 1s must reset tracker"

def test_malformed_metadata_outer_and_values():
    cand = load_candidate()
    tracker = cand.Tracker()
    tracker.update(0.0, [(0.0, 0.0)])
    tracker.update(0.05, [(0.02, 0.0)])

    # 1. Outer metadata invalid: string, list, int -> behave as absent, no drop, no crash
    for malformed_outer in ["string_meta", [1, 2, 3], 42]:
        tr = tracker.update(0.10, [(0.04, 0.0)], meta=malformed_outer)
        assert len(tr) == 1, f"Observation dropped on malformed outer {malformed_outer}"
        assert tr[0][0] == 0.04 and tr[0][1] == 0.0

    # clusters set_meta guard: malformed outer dict must not crash clusters
    pts = [(1.0, 0.0), (1.05, 0.0), (1.10, 0.0)]
    for malformed_outer in ["string_meta", [1, 2, 3], 42]:
        res = cand.clusters(pts, origin=(0., 0.), meta=malformed_outer)
        assert isinstance(res, list)

    # 2. Non-numeric / bool / non-finite coordinates in metadata
    raw = (0.06, 0.0)
    malformed_coords = [
        ((True, 0.0), (False, 0.10)),         # bool members must be rejected!
        (("0.06", 0.0),),                     # string coordinate
        ((None, 0.0),),                       # None coordinate
        ((float('nan'), 0.0),),               # NaN coordinate
        ((float('inf'), 0.0),),               # Inf coordinate
        ((0.06, 0.0, 0.0),),                  # 3-element tuple
        (0.06, 0.0),                          # flat tuple, not tuple of tuples
        ((0.06,),),                           # 1-element tuple
    ]
    t = 0.15
    for bad_m in malformed_coords:
        t += 0.05
        raw_pt = (round(t * 0.4, 2), 0.0)
        meta = {raw_pt: bad_m}
        tr = tracker.update(t, [raw_pt], meta=meta)
        assert len(tr) == 1, f"Observation dropped for bad metadata: {bad_m}"
        assert tr[0][0] == raw_pt[0] and tr[0][1] == raw_pt[1], f"Compensated using bad meta: {bad_m}"

    # 3. Oversized offset > 0.16
    t += 0.05
    raw_os = (round(t * 0.4, 2), 0.0)
    meta_os = {raw_os: ((raw_os[0], -0.20), (raw_os[0], 0.20))}
    tr = tracker.update(t, [raw_os], meta=meta_os)
    assert len(tr) == 1
    # Single leg following oversized pair must fall back to raw
    t += 0.05
    raw_s = (round(t * 0.4, 2), 0.10)
    tr = tracker.update(t, [raw_s], meta={raw_s: (raw_s,)})
    assert tr[0][1] == 0.10, "Oversized pair was recorded and used"

    # 4. Injected malformed pair memory in track
    injected_pairs = [
        "garbage",
        (t, "bad_o1", (0.0, 0.10)),
        (t, (True, 0.0), (0.0, 0.10)),
        (float('nan'), (0.0, -0.10), (0.0, 0.10)),
        (t, (0.0, -0.20), (0.0, 0.20)),
    ]
    for bad_pair in injected_pairs:
        tracker.tracks[0]['pair'] = bad_pair
        t += 0.05
        raw_inj = (round(t * 0.4, 2), 0.10)
        tr = tracker.update(t, [raw_inj], meta={raw_inj: (raw_inj,)})
        assert len(tr) == 1
        assert tr[0][1] == 0.10, f"Injected bad pair {bad_pair} caused non-raw center {tr[0][1]}"

def test_two_people_45_apart_no_birth_drop():
    cand = load_candidate()
    tracker = cand.Tracker()
    t = 0.0
    dt = 0.05
    for i in range(10):
        t += dt
        x = i * 0.5 * dt
        c_a = (x, 0.0)
        c_b = (x, 0.45)
        meta = {
            c_a: ((x, -0.08), (x, 0.08)),
            c_b: ((x, 0.37), (x, 0.53)),
        }
        tr = tracker.update(t, [c_a, c_b], meta=meta)
        assert len(tr) == 2, f"Frame {i}: expected 2 tracks, got {len(tr)}"

def test_input_sort_distinct_offsets_and_conflict():
    cand = load_candidate()
    tracker = cand.Tracker()
    # Establish Track A at y=0.0 (offset +/-0.06) and Track B at y=1.0 (offset +/-0.12)
    meta0 = {
        (0.0, 0.0): ((0.0, -0.06), (0.0, 0.06)),
        (0.0, 1.0): ((0.0, 0.88), (0.0, 1.12)),
    }
    tracker.update(0.0, [(0.0, 0.0), (0.0, 1.0)], meta=meta0)
    meta1 = {
        (0.02, 0.0): ((0.02, -0.06), (0.02, 0.06)),
        (0.02, 1.0): ((0.02, 0.88), (0.02, 1.12)),
    }
    tr = tracker.update(0.05, [(0.02, 0.0), (0.02, 1.0)], meta=meta1)
    assert len(tr) == 2
    born_a = tr[0][4]
    born_b = tr[1][4]

    # Present single leg observations in REVERSE ORDER: B first, then A
    # Single leg B at y=1.12, Single leg A at y=0.06
    c_b_single = (0.04, 1.12)
    c_a_single = (0.04, 0.06)
    meta_rev = {
        c_b_single: (c_b_single,),
        c_a_single: (c_a_single,),
    }
    tr2 = tracker.update(0.10, [c_b_single, c_a_single], meta=meta_rev)
    assert len(tr2) == 2
    # Verify per-track association and compensation:
    # Find tracks near y=0.0 and y=1.0
    tr_a = [p for p in tr2 if abs(p[1] - 0.0) < 0.1]
    tr_b = [p for p in tr2 if abs(p[1] - 1.0) < 0.1]
    assert len(tr_a) == 1 and len(tr_b) == 1, f"Tracks misidentified: {tr2}"
    # Track A compensated near 0.0, Track B compensated near 1.0
    assert abs(tr_a[0][1] - 0.0) < 0.03, f"Track A Y not compensated: {tr_a[0][1]}"
    assert abs(tr_b[0][1] - 1.0) < 0.03, f"Track B Y not compensated: {tr_b[0][1]}"
    # Born times / IDs preserved without reset
    assert abs(tr_a[0][4] - 0.10) < 1e-4 and abs(tr_b[0][4] - 0.10) < 1e-4

    # None-conflict sentinel test: meta[(x, y)] = None
    # Must fallback to raw center for BOTH x and y; points history must not be contaminated
    meta_conf = {(0.06, 0.0): None}
    tr_conf = tracker.update(0.15, [(0.06, 0.0)], meta=meta_conf)
    tr_conf_a = [p for p in tr_conf if abs(p[1] - 0.0) < 0.1]
    assert len(tr_conf_a) == 1
    assert tr_conf_a[0][0] == 0.06 and tr_conf_a[0][1] == 0.0
    assert tracker.tracks[0]['raw'] == (0.15, 0.06, 0.0)
    assert tracker.tracks[0]['points'][-1][1:] == (0.06, 0.0)

def test_sudden_90deg_gait_change_ambiguous_raw():
    cand = load_candidate()
    tracker = cand.Tracker()
    tracker.update(0.0, [(0.0, 0.0)])
    meta_pair = {(0.05, 0.0): ((0.05, -0.10), (0.05, 0.10))}
    tracker.update(0.05, [(0.05, 0.0)], meta=meta_pair)

    raw = (0.10, 0.0)
    meta_amb = {raw: ((0.10, 0.0),)}
    tr = tracker.update(0.10, [raw], meta=meta_amb)
    assert tr[0][0] == 0.10 and tr[0][1] == 0.0
    assert tracker.tracks[0]['points'][-1][1:] == (0.10, 0.0)

def test_raw_observed_leg_inside_0_4_after_comp():
    cand = load_candidate()
    tracker = cand.Tracker()
    tracker.update(0.0, [(0.0, 0.0)])
    meta_pair = {(0.05, 0.0): ((0.05, -0.12), (0.05, 0.12))}
    tracker.update(0.05, [(0.05, 0.0)], meta=meta_pair)

    raw_leg = (0.10, 0.12)
    meta_single = {raw_leg: (raw_leg,)}
    tr = tracker.update(0.10, [raw_leg], meta=meta_single)
    comp_x, comp_y = tr[0][0], tr[0][1]

    # Assert expected compensated center
    assert abs(comp_y - 0.0) < 0.03, f"Expected compensated Y near 0, got {comp_y}"
    # Assert raw leg containment within 0.40m
    dist = math.hypot(raw_leg[0] - comp_x, raw_leg[1] - comp_y)
    assert dist <= 0.40, f"Raw leg {raw_leg} not inside 0.4m of compensated center {(comp_x, comp_y)}"
    # Assert history and raw state
    assert tracker.tracks[0]['raw'] == (0.10, raw_leg[0], raw_leg[1])
    assert tracker.tracks[0]['points'][-1][1:] == (comp_x, comp_y)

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
        test_malformed_metadata_outer_and_values,
        test_two_people_45_apart_no_birth_drop,
        test_input_sort_distinct_offsets_and_conflict,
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
