**Decision:** prototype raw-surface stationarity veto on motion *promotion*, combined with the visibility gate. The visibility gate alone is proven insufficient: replay still had 37 false-body frames and 80 remaining candidate frames. Geometry cannot separate a short flat noisy facet from a far large arc. Your first false part has chord .142 and residual .017 at r .224, which no fit can resolve. Temporal consistency of raw returns can.

Do not add more classifier gates. No concave-gate fallback ban, no rectangle widening.

## Prototype B (test this next)

**1. Keep the visibility check as a necessary filter.** Apply it only in the 3-point `.12<radius<.40` branch. The fallback branch already picks the far center.
```python
# in clusters(), 3-point body branch
elif .12<radius<.40 and residual<.025 and math.dist((x,y),origin)>sum(math.dist(p,origin) for p in part)/len(part):
    accepted=(x,y)
```

**2. Add a stationarity veto before tracks feed risk, prediction and `was_moving`.** Tracker, association and retention stay unchanged. The veto only blocks *new* promotion. Tracks already `was_moving` are never revoked, so a stopped observed person stays protected.
```python
def stationary_fraction(center,now_pts,old_pts,r=.30,tol=.025):
    # ponytail: brute-force NN, fine for <~200 local pts; KD-tree if scans densify.
    near=[p for p in now_pts if math.dist(p,center)<r]
    if len(near)<5:return 0.
    old=[q for q in old_pts if math.dist(q,center)<r+.2]
    return sum(any(math.dist(p,q)<tol for q in old) for p in near)/len(near)
```
In `main()`, declare `surface_hist=deque(maxlen=20)` next to `pending`. In `process_scan`, right after `tracks=tracker.update(...)`:
```python
old=next((pts for s,pts in surface_hist if .4<=t-s<=.7),None)
surface_hist.append((t,retention_points))
if old is not None:
    for tr in tracker.tracks:
        if not tr.get('was_moving') and math.hypot(tr['vx'],tr['vy'])>.12:
            _,x,y=tr['points'][-1]
            if stationary_fraction((x,y),retention_points,old)>=.7:tr['vx']=tr['vy']=0.
tracks=[(p['points'][-1][1],p['points'][-1][2],p['vx'],p['vy'],t-p['born']) for p in tracker.tracks]
```
Points are already in `odom`, so ego motion is compensated. Lookback is 0.4 to 0.7 s, and the veto is skipped if no frame exists in that window.

**Why it preserves true targets:**
- A leg at .3 m/s moves .15 m in .5 s, more than the leg diameter of .134 m. Few returns match within .025 m.
- On an r .22 proxy moving .15 m, only returns where motion is nearly tangent match (|cos|<.17), roughly 10 to 20%. That is well below the 70% veto threshold.
- Noise of .003 m is far under the .025 m tolerance.

**Self-check** (`check_stationary.py`):
```python
import math,random
from adam_dynamic_speed_guard import stationary_fraction
random.seed(0);n=lambda:random.gauss(0,.003)
flat=[(5.8+i*.007+n(),-.365+n()) for i in range(22)]
flat2=[(5.8+i*.007+n(),-.365+n()) for i in range(22)]
assert stationary_fraction((5.87,-.37),flat2,flat)>=.7
arc=lambda cx:[(cx+.22*math.cos(a)+n(),.22*math.sin(a)+n()) for a in [math.radians(d) for d in range(120,241,4)]]
assert stationary_fraction((3.0,0),arc(3.0),arc(2.85))<.7  # .3m/s x .5s
print('ok')
```

## Replay acceptance (no "pass" claim until all hold)
- False-body frames: 0, against an original 4 and the visibility-only result of 37. Report remaining candidate frames as well; 80 is the current baseline.
- True leg and proxy tracks, 60–180° arc with .003 noise: `was_moving` onset delayed ≤1 frame versus baseline.
- Observer that stops: stays in `/dynamic_obstacle_bodies` until passed.
- Per-scan processing time logged and not worse than +2 ms at p95.

## If B fails
- **Slow pedestrians (<.1 m/s) get vetoed:** lower the ratio to .6 or extend the lookback to .7 s. Do not touch geometry.
- **Static facets still promote because the 70% threshold isn't reached** (association hopping between hypotheses): veto on the cluster's own raw points rather than a radius around the center. This is a bigger diff, so try it only then.

Skipped: KD-tree and per-track stationarity history. Add them if p95 latency or slow-walker misses show up in replay.