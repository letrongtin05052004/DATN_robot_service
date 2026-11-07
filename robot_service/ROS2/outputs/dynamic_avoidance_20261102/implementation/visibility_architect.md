## Root cause

Body circumcircle branch accepts any 3-point circle with `.12<r<.40`, `residual<.025`, but never checks which side of the arc the center is on. A noisy flat box edge fits a circle bulging away from the sensor. Its center lands in front of the surface: `D=.481` vs mean point `D=.697`, wrong side by `.216 m`.

## Is the centroid gate valid?

Yes, including near-tangent and occluded bodies. Proof:

- For a circle with center `C`, radius `r`, sensor distance `D>r`, every visible point has range in `[D-r, sqrt(D²-r²)]`.
- `sqrt(D²-r²) < D` strictly, so every visible point is closer than `C`.
- Any subset of the visible arc (occluded, tangent sliver, 60..180°) has its mean closer than `C`.

Margins:

- **Worst case, a pure tangent sliver:** `D - sqrt(D²-r²) ≈ r²/2D` = `.0054 m` at `r=.22`, `D=4.5`. That still clears `.003` noise, because the mean always includes nearer points.
- **60° front arc:** margin about `.21 m`.
- **Captured scan:** wrong side by `.216 m`, so no threshold tuning is involved.
- **Near-tangent fit that fails the gate:** noise has flipped the curvature, so that circle is geometrically wrong and rejecting it is correct.

Frame and rotation:

- `origin` is the laser translation in the same frame as the points.
- The gate uses only distances, so it is invariant to sensor rotation and odom/map offset.

## Dot-surface vs centroid

| Option | Behavior |
|---|---|
| Per-point dot, `(p-C)·(o-C)>0` for all `p` | Stricter. Tangent points sit at dot ≈ 0, so noise rejects real occluded bodies (`leg_surfaces` needs a `-.001` slack for this). |
| Mean dot | Equivalent to the centroid gate in practice. No benefit. |
| Centroid gate | One scalar, no tolerance. Chosen. |

## Patch: one guard, everything else unchanged

```python
                        elif .12<radius<.40 and residual<.025 and math.dist((x,y),origin)>math.hypot(sum(xs)/len(xs)-origin[0],sum(ys)/len(ys)-origin[1]):
                            # Visible convex body: center lies behind its visible surface.
                            accepted=(x,y)
```

What happens to the captured part after rejection:

- It falls to `leg_surfaces`, which returns `[]`.
- It then reaches the proxy fallback, where residual `.03033 > .025` rejects it.
- No `rectangular_corner` change is needed.

## Test: `test_body_visibility.py`

```python
#!/usr/bin/env python3
"""Run: python3 test_body_visibility.py [scans.jsonl]. Module: dynamic_speed_guard.py."""
import json,math,random,sys
from dynamic_speed_guard import clusters,Tracker

def scan_points(s):
    lx,ly,la=s['laser_odom'];pts=[]
    for i,v in enumerate(s['ranges']):
        if not math.isfinite(v) or not max(.15,s['range_min'])<v<min(5.,s['range_max']):pts.append(None);continue
        a=la+s['angle_min']+i*s['angle_increment'];pts.append((lx+v*math.cos(a),ly+v*math.sin(a)))
    return pts,(lx,ly)

def to_map(s,p):
    x,y,a=s['odom_map'];return (x+math.cos(a)*p[0]-math.sin(a)*p[1],y+math.sin(a)*p[0]+math.cos(a)*p[1])

# 1) Captured first false scan: no body within .3m of false center / box.
s=json.load(open('fixtures/first_false_242_2.json'))
pts,o=scan_points(s)
for g in clusters(pts,o):
    m=to_map(s,g)
    assert math.dist(m,(2.09188,10.62625))>.3 and math.dist(m,(2.,11.025))>.5,m

# 2) True r=.22 bodies: front arcs 60..180deg, noise .003, any rotation/range.
rng=random.Random(0);miss=0;n=0
for yaw in [k*math.pi/6 for k in range(12)]:
    for D in [.8,1.5,2.5,4.]:
        for arc in [60,90,120,180]:
            ox,oy=rng.uniform(-3,3),rng.uniform(-3,3)
            cx,cy=ox+D*math.cos(yaw),oy+D*math.sin(yaw);back=math.atan2(oy-cy,ox-cx);h=math.radians(arc)/2
            arcpts=[(cx+.22*math.cos(back+t)+rng.gauss(0,.003),cy+.22*math.sin(back+t)+rng.gauss(0,.003))
                    for t in [-h+2*h*k/30 for k in range(31)]]
            arcpts.sort(key=lambda p:math.atan2(p[1]-oy,p[0]-ox))
            n+=1;g=clusters(arcpts,(ox,oy))
            if not any(math.dist(c,(cx,cy))<.12 for c in g):miss+=1
assert miss==0,(miss,n)

# 3) Gate property on occluded/near-tangent sub-arcs: visible-arc centroid always nearer than center.
for _ in range(20000):
    D=rng.uniform(.5,5.);r=rng.uniform(.12,.40);lim=math.asin(r/D)
    # visible half-angle about back direction is acos(r/D); pick any sub-arc
    vis=math.acos(r/D);a0=rng.uniform(-vis,vis);a1=rng.uniform(a0,vis)
    ps=[(D+r*math.cos(math.pi+t),r*math.sin(math.pi+t)) for t in [a0+(a1-a0)*k/10 for k in range(11)]]
    mx=sum(p[0] for p in ps)/11;my=sum(p[1] for p in ps)/11
    assert D>math.hypot(mx,my)

# 4) Full raw replay (box-only, no map filter = stricter): no was_moving.
if len(sys.argv)>1:
    tr=Tracker()
    for line in open(sys.argv[1]):
        s=json.loads(line);pts,o=scan_points(s)
        tr.update(s['sim_s'],clusters(pts,o),[p for p in pts if p],o)
        for q in tr.tracks:
            assert not(s['sim_s']-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2),(s['sim_s'],q['points'][-1])
print('ok')
```

Notes:

- Save the first-scan JSON as `fixtures/first_false_242_2.json`.
- Run the full replay with `python3 test_body_visibility.py scans.jsonl`.
- **Legs:** the leg branch (`.045<r<.10`) has the same flaw. Skipped per your request; add the same guard if a leg false positive appears.