"""Max jump of global plan length between consecutive plans (same phase): ratio and +metres. Gate design for a detour hysteresis."""
import json, math, sys, os
def L(p): return sum(math.hypot(b[0]-a[0], b[1]-a[1]) for a, b in zip(p, p[1:]))
rows = []
for f in sys.argv[1:]:
    try: d = json.load(open(f))
    except Exception: continue
    best = (0, 0, None)
    for a, b in zip(d, d[1:]):
        if a.get('phase') != b.get('phase') or len(a['points']) < 2: continue
        la, lb = L(a['points']), L(b['points'])
        extra = lb - la; ratio = lb / max(la, 0.5)
        if extra > best[1]: best = (ratio, extra, round(b['sim_s'], 1))
    case = f.split('/')[-2]
    rows.append((case, best, f.split('outputs/')[1][:55]))
for case, (r, e, t), n in sorted(rows):
    print(f"{case:9s} max_extra={e:6.1f} m ratio={r:5.1f} t={t} {n}")
