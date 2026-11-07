# Straight-window failure diagnosis (outputs only)

Finding: no outbound/return path mix-up. Collector selects first map plan for **each matching leg** independently. Return first plan direction correct, starts near(−5,10.95), ends(8,10.5). It freezes initial plan despite online replanning; actual Home path later changes avoidance side. Strict.05m cross-track plus.1rad heading/chord criteria prevent long straight window even during sustained.59m/s travel. Prior FAIL preserved; no gate edit or relaxation.

Evidence uses actual `_path_ref` and `_straight_geometry` imports from `scripts/test_dynamic_navigation.py`, finalized v2 speed rows/control plans. No product edit or simulation.

## Exact causes

- First Home plan receipt125.291: x2 plan y10.350426 (below box). Plan receipt134.025: x2 y11.647873 (above box). At139.616: x2 y11.599634. Box detour and online path association differ materially.
- Actual145.12 robot(1.691,11.582), speed>=.5, cross-distance to frozen first plan1.156m; chord deviation.148m, heading error.276rad. First-plan geometry cannot characterize chosen upper passing side as aligned.
- Home open straight137.86 robot(−2.553,11.102), speed>=.5, frozen plan y10.95: cross-distance.152m; chord straight0, heading error.008rad. Geometry straight/heading good, lateral tolerance fails. At139.68 cross.144m and heading.012rad. So 0s is not solely box-side flip; sustained lateral offset also disqualifies straight rows.
- Home fast/goal-far rows1039: cross<=.05 only38; chord deviation<=.05 in591; heading<=.1 in376; all three simultaneously0. Audit phases: start75, in_place_turn319, restart74, steady1021, goal_approach345, straight0.
- Outbound same actual-helper breakdown:999fast/goal-far rows; cross610, chord566, heading488, combined273. Straight window2.18s. At118.86 (−2.271,10.948), heading error.003, chord0 but cross.052 marginally exceeds.05. Strict criterion explains fragmentation; no threshold rounding applied.
- Diagnostic association with latest received same-leg map plan gives Home34 aligned fast rows and outbound422. This is **not** rerun PASS and does not establish a3s window. Merely replacing frozen plan is insufficient proof.

## Reproduce actual predicates

Run from ROS2 workspace; reads saved artifacts only:

```bash
PYTHONPATH=scripts python3 - <<'PY'
import json,pathlib,math,collections
from test_dynamic_navigation import _path_ref,_straight_geometry
p=pathlib.Path('outputs/dynamic_avoidance_20261102/live')
a=json.loads((p/'static_native_v2_speed.json').read_text())
plans=json.loads((p/'static_native_v2_control.json').read_text())['plans']
for leg,v in a['legs'].items():
 path=next(q['points'] for q in plans if q['phase']==leg and q['frame'] in ('map','/map'))
 c=collections.Counter()
 for row in v['rows']:
  if row['speed_mps']<.5 or row['goal_distance_m']<=.6:continue
  ref=_path_ref(path,row['x'],row['y']);g=_straight_geometry(path,ref)
  cross=ref[0]<=.05**2;chord=g is not None and g[0]<=.05
  heading=g is not None and abs(math.remainder(row['yaw']-g[1],2*math.pi))<=.1
  c.update(fast=1,cross_ok=int(cross),chord_ok=int(chord),yaw_ok=int(heading),all=int(cross and chord and heading))
 print(leg,dict(c),v['audit']['straight_longest_s'],v['audit']['failures'])
PY
```

Original collector stores plan receipt time but no path header stamp/goal ID. Phase+correct endpoints make direction unambiguous here; future task could improve explicit temporal plan association if specification demands active replanned path. That is separate behavior/measurement design, requires review and cannot retroactively turn current unchanged-gate FAIL into PASS. Current fixed-plan gate still valid as preregistered criterion, but `straight_window=0` must be described as failure of strict path/alignment evidence, not “never drove fast on straight segments.”

Smallest next decision: specify whether acceptance's straight segment means alignment to initial global plan, active plan, or measured geometric straight travel. Preserve thresholds unless explicitly authorized. Noise candidate run can remain scored with current fixed-plan criterion; improvement in startup does not promise straight-window PASS.
