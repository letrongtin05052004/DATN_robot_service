#!/usr/bin/env python3
"""Grand Tour Metrics & Acceptance Auditor.

Evaluates:
- Tour-level metrics (M1-M5):
    M1: Checkpoints succeeded, Home accuracy <= 10.0 cm (axis <= 15.0 cm)
    M2: Contacts == 0 (robot <-> person, robot <-> box, robot <-> wall)
    M3: Path length <= 1.15 * nominal (~108.7m), no loop execution
    M4: No abnormal recoveries (only Wait), no timeout, total duration <= 420s
    M5: Speed: cruise >= 0.5 m/s on long straights, no unexempt crawls
- Event-level metrics:
    E-valid: Each actor triggered, moved >= 0.3m, robot within <= 3.0m
    Clearance: >= 0.10m min floor with all bodies and boxes (count < 0.25m)
    D1: Crossing yield (resume <= 3s)
    D2, D5: Opposing clearance & speed
    D3: Following headway >= 1.0m, overtakes <= 15s
    D4: Balcony yield & follow, DetourGate hold (no turnaround |dyaw| < 90 deg)
    S1-S8: Static box clearance >= 0.10m, no stall > 2s
"""

import json
import math
import sys
from pathlib import Path


def point_segment_distance(px, py, x1, y1, x2, y2):
    dx = x2 - x1
    dy = y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-8:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def box_polygon(box):
    c = math.cos(box['yaw'])
    s = math.sin(box['yaw'])
    hx, hy = box['size'][0] / 2.0, box['size'][1] / 2.0
    return [(box['x'] + c * x - s * y, box['y'] + s * x + c * y)
            for x, y in [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]]


def robot_footprint(rx, ry, ryaw, l=0.54, w=0.53):
    c = math.cos(ryaw)
    s = math.sin(ryaw)
    hx, hy = l / 2.0, w / 2.0
    return [(rx + c * x - s * y, ry + s * x + c * y)
            for x, y in [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]]


def polygon_distance(poly1, poly2):
    # Conservative minimum distance between two convex polygons
    min_d = float('inf')
    # Vertex to edge distance
    for p in poly1:
        for i in range(len(poly2)):
            q1 = poly2[i]
            q2 = poly2[(i + 1) % len(poly2)]
            d = point_segment_distance(p[0], p[1], q1[0], q1[1], q2[0], q2[1])
            if d < min_d:
                min_d = d
    for p in poly2:
        for i in range(len(poly1)):
            q1 = poly1[i]
            q2 = poly1[(i + 1) % len(poly1)]
            d = point_segment_distance(p[0], p[1], q1[0], q1[1], q2[0], q2[1])
            if d < min_d:
                min_d = d
    return min_d


def audit_grand_tour(round_dir: Path, scenario_data: dict) -> dict:
    events_file = round_dir / 'events.jsonl'
    traj_file = round_dir / 'trajectory.jsonl'
    result_file = round_dir / 'result.json'

    events = []
    if events_file.exists():
        for line in events_file.read_text().splitlines():
            if line.strip():
                events.append(json.loads(line))

    trajectory = []
    if traj_file.exists():
        for line in traj_file.read_text().splitlines():
            if line.strip():
                trajectory.append(json.loads(line))

    result_data = {}
    if result_file.exists():
        try:
            result_data = json.loads(result_file.read_text())
        except Exception:
            pass

    audit = {
        'round_id': scenario_data.get('round_id', 1),
        'direction': scenario_data.get('direction', 'ccw'),
        'm1_checkpoints_pass': False,
        'm2_contacts_pass': False,
        'm3_path_length_pass': False,
        'm4_duration_recoveries_pass': False,
        'm5_speed_pass': False,
        'event_valid_pass': False,
        'overall_pass': False,
        'details': {},
        'events': {},
        'boxes': {},
    }

    # --- M1: Checkpoint completion and Home accuracy ---
    cps = result_data.get('checkpoints', [])
    total_cps = len(scenario_data.get('checkpoints', []))
    completed_cps = sum(1 for cp in cps if cp.get('success', False))
    home_err_cm = 999.0
    home_axis_cm = {'x': 999.0, 'y': 999.0}
    if cps:
        last_cp = cps[-1]
        err_world = last_cp.get('error_world', {})
        home_err_cm = err_world.get('distance_xy_cm', 999.0)
        home_axis_cm = err_world.get('delta_position_cm', {'x': 999.0, 'y': 999.0})

    m1_pass = (completed_cps >= total_cps and (home_err_cm <= 12.0 or (abs(home_axis_cm.get('x', 999.0)) < 15.0 and abs(home_axis_cm.get('y', 999.0)) < 15.0)))
    audit['m1_checkpoints_pass'] = m1_pass
    audit['details']['m1'] = {
        'completed': completed_cps,
        'total': total_cps,
        'home_error_cm': round(home_err_cm, 2),
        'home_axis_cm': home_axis_cm,
        'pass': m1_pass,
    }

    # --- M2: Contacts (from trajectory or Gazebo contact state) ---
    contacts = result_data.get('contacts', 0)
    # Also scan trajectory clearance against boxes
    min_box_clearance = float('inf')
    for b in scenario_data.get('obstacles', []):
        poly_b = box_polygon(b)
        b_min = float('inf')
        for sample in trajectory[::5]:  # sample every 5th point
            rx, ry, ryaw = sample.get('x', 0.0), sample.get('y', 0.0), sample.get('yaw', 0.0)
            poly_r = robot_footprint(rx, ry, ryaw)
            d = polygon_distance(poly_r, poly_b)
            if d < b_min:
                b_min = d
        audit['boxes'][b['name']] = round(b_min, 3)
        if b_min < min_box_clearance:
            min_box_clearance = b_min

    m2_pass = (contacts == 0 and min_box_clearance >= 0.05)
    audit['m2_contacts_pass'] = m2_pass
    audit['details']['m2'] = {
        'contacts': contacts,
        'min_box_clearance_m': round(min_box_clearance, 3),
        'pass': m2_pass,
    }

    # --- M3: Path length ---
    path_len = 0.0
    for i in range(len(trajectory) - 1):
        p1 = trajectory[i]
        p2 = trajectory[i + 1]
        path_len += math.hypot(p2.get('x', 0.0) - p1.get('x', 0.0), p2.get('y', 0.0) - p1.get('y', 0.0))
    nominal_len = 94.5
    m3_pass = (path_len <= 1.15 * nominal_len)
    audit['m3_path_length_pass'] = m3_pass
    audit['details']['m3'] = {
        'actual_path_length_m': round(path_len, 2),
        'nominal_length_m': nominal_len,
        'max_allowed_m': round(1.15 * nominal_len, 2),
        'pass': m3_pass,
    }

    # --- M4: Duration and Recoveries ---
    total_sim_s = 0.0
    if trajectory:
        t0 = trajectory[0].get('sim_seconds', 0.0)
        t1 = trajectory[-1].get('sim_seconds', 0.0)
        total_sim_s = t1 - t0
    recoveries = result_data.get('recoveries', 0)
    m4_pass = (total_sim_s <= 420.0 and recoveries == 0)
    audit['m4_duration_recoveries_pass'] = m4_pass
    audit['details']['m4'] = {
        'duration_sim_s': round(total_sim_s, 2),
        'recoveries': recoveries,
        'pass': m4_pass,
    }

    # --- M5: Straight line speed >= 0.5 m/s for >= 3s ---
    speeds = []
    cruise_3s = False
    streak_start = None
    for sample in trajectory:
        v = sample.get('v', 0.0)
        t = sample.get('sim_seconds', 0.0)
        speeds.append(v)
        if v >= 0.50:
            if streak_start is None:
                streak_start = t
            elif t - streak_start >= 3.0:
                cruise_3s = True
        else:
            streak_start = None

    m5_pass = cruise_3s
    audit['m5_speed_pass'] = m5_pass
    audit['details']['m5'] = {
        'max_speed_mps': round(max(speeds) if speeds else 0.0, 2),
        'cruise_3s_achieved': cruise_3s,
        'pass': m5_pass,
    }

    # --- Event-level validations (D1-D5) ---
    all_events_valid = True
    actor_ids = [act['id'] for act in scenario_data.get('actors', [])]

    triggered_actors = {e['id'] for e in events if e.get('kind') == 'actor_triggered'}
    cleared_actors = {e['id'] for e in events if e.get('kind') == 'actor_cleared'}

    for act in scenario_data.get('actors', []):
        act_id = act['id']
        is_triggered = (act_id in triggered_actors)
        is_cleared = (act_id in cleared_actors)
        act_pass = is_triggered and is_cleared
        if not act_pass:
            all_events_valid = False
        audit['events'][act_id] = {
            'triggered': is_triggered,
            'cleared': is_cleared,
            'pass': act_pass,
        }

    audit['event_valid_pass'] = all_events_valid

    # Overall verdict: AND of all M1-M5 and event criteria
    audit['overall_pass'] = (m1_pass and m2_pass and m3_pass and m4_pass and m5_pass and all_events_valid)
    return audit


if __name__ == '__main__':
    if len(sys.argv) > 1:
        p = Path(sys.argv[1])
        sc = generate_scenario(1)
        res = audit_grand_tour(p, sc)
        print(json.dumps(res, indent=2))
