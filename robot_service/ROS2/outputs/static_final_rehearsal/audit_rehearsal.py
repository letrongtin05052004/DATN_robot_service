#!/usr/bin/env python3
"""Post-run audit for the static final rehearsal (ground-truth trajectory from the dashboard session).

usage: audit_rehearsal.py <manual_room_tests/SESSION_DIR> [--yaml obstacles.yaml]
Per leg (test_id): nav2 status, arrival error, recoveries, min PADDED-footprint clearance to every
rehearsal obstacle (convex polygon distance; cylinder = 48-gon), moving-speed stats.
Footprint: nav2_iuh_centered.yaml [[.26,.25],[.26,-.25],[-.26,-.25],[-.26,.25]] + padding .01.
"""
import argparse, csv, json, math
from pathlib import Path
import yaml

FP = [(.27, .26), (.27, -.26), (-.27, -.26), (-.27, .26)]


def poly_obstacle(o):
    if o['shape'] == 'cylinder':
        return [(o['x'] + o['radius'] * math.cos(2 * math.pi * k / 48), o['y'] + o['radius'] * math.sin(2 * math.pi * k / 48)) for k in range(48)]
    a, b = o['size'][0] / 2, o['size'][1] / 2; c, s = math.cos(o.get('yaw', 0.)), math.sin(o.get('yaw', 0.))
    return [(o['x'] + c * x - s * y, o['y'] + s * x + c * y) for x, y in ((a, b), (a, -b), (-a, -b), (-a, b))]


def footprint(x, y, yaw):
    c, s = math.cos(yaw), math.sin(yaw); return [(x + c * a - s * b, y + s * a + c * b) for a, b in FP]


def seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; l2 = dx * dx + dy * dy
    t = 0. if l2 == 0 else max(0., min(1., ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def inside(p, poly):
    sign = None
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        cr = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        if cr != 0:
            if sign is None: sign = cr > 0
            elif sign != (cr > 0): return False
    return True


def poly_dist(P, Q):
    if any(inside(p, Q) for p in P) or any(inside(q, P) for q in Q): return 0.
    d = min(seg_dist(p, Q[i], Q[(i + 1) % len(Q)]) for p in P for i in range(len(Q)))
    return min(d, min(seg_dist(q, P[i], P[(i + 1) % len(P)]) for q in Q for i in range(len(P))))


def main():
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument('session', type=Path)
    ap.add_argument('--yaml', type=Path, default=Path(__file__).with_name('obstacles.yaml')); a = ap.parse_args()
    obs = yaml.safe_load(a.yaml.read_text())['obstacles']; polys = {o['name']: poly_obstacle(o) for o in obs}
    rows = list(csv.DictReader((a.session / 'results.csv').open(encoding='utf-8-sig')))
    traj = [json.loads(l) for l in (a.session / 'trajectory.jsonl').open()]
    report = []
    for r in rows:
        tid = int(r['test_id']); pts = [p for p in traj if p['test_id'] == tid and p['phase'] == 'RUNNING']
        clear = {}
        for p in pts:
            fp = footprint(p['x'], p['y'], p['yaw'])
            for n, q in polys.items():
                if math.hypot(p['x'] - q[0][0], p['y'] - q[0][1]) > 2.5: continue
                d = poly_dist(fp, q)
                if n not in clear or d < clear[n][0]: clear[n] = (d, round(p['sim_s'], 2))
        sp = [math.hypot(b['x'] - a_['x'], b['y'] - a_['y']) / (b['sim_s'] - a_['sim_s']) for a_, b in zip(pts, pts[1:]) if b['sim_s'] > a_['sim_s']]
        mv = sorted(v for v in sp if v > .05)
        report.append({'test_id': tid, 'destination': r['destination_id'], 'nav2_status': r['nav2_status'],
                       'xy_cm': round(float(r['xy_cm']), 2) if r['xy_cm'] else None, 'accuracy_result': r['accuracy_result'],
                       'recoveries': r['recoveries'], 'origin': r['origin'],
                       'min_clearance_cm': {n: round(100 * d, 2) for n, (d, _) in sorted(clear.items())},
                       'contact': any(d <= 0. for d, _ in clear.values()),
                       'speed_moving': {'n': len(mv), 'median': round(mv[len(mv) // 2], 3) if mv else None, 'max': round(mv[-1], 3) if mv else None,
                                        'frac_below_0.3': round(sum(v < .3 for v in mv) / len(mv), 3) if mv else None}})
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
