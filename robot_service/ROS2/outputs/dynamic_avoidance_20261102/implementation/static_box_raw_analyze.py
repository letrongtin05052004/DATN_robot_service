import gzip,json,math,pathlib,collections
out=pathlib.Path(__file__).resolve().parent
r=json.loads((out/'static_box_raw_report.json').read_text());fs=json.load(gzip.open(out/'static_box_raw_frames.json.gz','rt'))
assert r['replayed_frames']==r['body_exact_frames']==r['tracks_exact_frames']
assert not r['fidelity_failures']
assert len(r['latches'])==1
l=r['latches'][0];t=l['sim_s'];born=l['track']['born']
selected=[f for f in fs if t-2<=f['sim_s']<=t+1.2]
kinds={k:[{'sim_s':f['sim_s'],'world':e['world']} for f in fs for e in f['events_near_box'] if e['kind']==k and not e['structure_rejected']] for k in ['pair','single_leg','body_arc','proxy_fallback']}
def n(x):return f'{x:.6f}'
table=[]
for f in selected:
 q=next((q for q in f['tracks'] if q['born']==born),None)
 if q:
  e=q['match'];table.append('| '+ ' | '.join([n(f['sim_s']),e['kind'] if e and q['matched_this_scan'] else 'no cluster (retained)',f"({q['world'][0]:.6f}, {q['world'][1]:.6f})",n(q['speed']),str(q.get('was_moving',False)),str(len(f['published']))])+' |')
support=[]
for target in [293.1,293.4,293.7]:
 f=next(f for f in fs if abs(f['sim_s']-target)<1e-6)
 for e in f['events_near_box']:
  for i,leg in enumerate(e['leg_sources']):
   pts=leg['fit']['inliers_world'];support.append({'sim_s':target,'leg':i,'source':leg['source'],'center_map':leg['world'],'inlier_count':len(pts),'inlier_x_range':[min(p[0] for p in pts),max(p[0] for p in pts)],'inlier_y_range':[min(p[1] for p in pts),max(p[1] for p in pts)]})
evidence={'latch':l,'branch_occurrences_near_box':kinds,'raw_leg_inlier_support':support,'causal_frames':selected}
(out/'static_box_raw_evidence.json').write_text(json.dumps(evidence,indent=2))
text='''# STATIC box: raw cluster and tracker discontinuity

Only raw sensing/tracker diagnosis. Product guard, MPPI config and simulator untouched.

## Result

First published false body: **sim 293.700000 s**, track born **292.100000 s**, body odom **(5.951805102, -0.422410237)**, map **(2.053461064, 10.893331500)**, velocity odom **(0.102858678, 0.109885986) m/s**, speed **0.150515241 m/s**. Published body absent at 293.6; present for 11 headers, 293.7–294.7; absent again at 294.8.

Root observation failure is **two false leg fits on a static box**, followed by a change in which visible box face supplies second fitted leg. No body-arc/proxy branch switch occurs in the track that latches. Pair center shifts 9.5356 cm in odom between 293.1 and 293.4, after two frames without a cluster; same track association survives. OLS/EMA interprets changing fit location as motion and crosses existing speed gate four pair observations later. `was_moving` then creates the discrete absent/present body output change.

## Replay fidelity and scope

Bag `live/static_fix_A_bag`: 1,965 `/dynamic_obstacle_tracks`, 1,965 `/dynamic_obstacle_bodies`, 1,962 `/scan`, 15,698 `/tf`, one `/tf_static`, one `/map`. Replayed only scan headers present in dynamic-track payload stamps, using original clustering, static-map exclusion, tracker, and latch condition. Instrumentation records list append/extend events and leg-fit inliers; geometry, candidate order and tracker equations unchanged.

**1,955 / 1,955 replayable headers match body cardinality and one-to-one positions within 1e-6**, including empty frames. Complete published track payload (positions, vx/vy, confirmation age) also matches 1,955 / 1,955. There are 11 nonempty body frames and one latch. This is not a nearest-neighbor-only fidelity claim.

Unavailable: processed headers 251.3/251.4/251.5 lack captured scans; 251.6–252.2 lack early captured TF. Replayed interval 252.3–447.7. Do not claim lossless replay of all 1,965 processed headers. Latch lies over 40 s after missing initial data. Bag `/map` used, no fallback snapshot. One map data checksum: `822be459fe0a6feaae2e583b1ff68f7c29003fcd15f5baea688c53e9dd8967c1`. Guard SHA256: `8a756ffaabcdabf9139bb227688ca08c27cc729a79dbb89891a9814a720c15e3`.

Known box world center (2,11.025), size (.4,.32), used only for retrospective association. Table coordinates are transformed **map** coordinates; no simulator identity entered detection. Approximate box extent x=[1.8,2.2], y=[10.865,11.185] gives context; map/world registration and LiDAR noise explain small offset and prohibit treating these bounds as exact per-return truth.

## Exact causal sequence

At 293.1, robust `leg_surfaces` returns two .067 m leg-prior fits, both near x=2.15, separated mostly along y. First fit is near lower/right corner; second fit uses right-face returns with x=[2.198296,2.212835], y=[10.987435,11.091461]. Their mean is (2.148057,10.966565).

At 293.2/293.3 no accepted candidate, but `.4 s` association retention preserves history. At 293.4, first leg remains near (2.144081,10.905158), but second fit relocates to (2.013056,10.896508), supported by lower-face returns x=[1.980207,2.052353], y=[10.824686,10.848132]. Pair mean becomes (2.078568,10.900833). This **right-face to lower-face fit substitution**, not real box translation, moves representative center diagonally. Pair association distance is below existing `.40 m` gate, so born time and old history persist.

At 293.7 second leg is (1.968978,10.895515), still supported by lower-face returns, x=[1.910254,2.045059], y=[10.826658,10.859197]. First leg is (2.137944,10.891148). Pair separation .169 m passes `.12 < separation < .32`. Both extracted via robust leg-surface fallback; no true leg, accepted body arc or proxy radius needed.

At latch, 1-second OLS window contains 9 observations, 292.7–293.7; raw OLS slope odom=(.122145577,.117846671). Previous EMA velocity=(.083571779,.101925302); `.5 previous + .5 OLS` gives (.102858678,.109885986), speed .150515241. Previous speed=.131806712 at 293.6. Track age=1.6 s satisfies age>.45; `.15 < speed < 1.2` sets `was_moving=True`. This is an explicit threshold-driven publication discontinuity from a continuous false-fit drift, not a claim that physical motion starts at 293.7.

| sim s | cluster supplying current point | map center x,y | estimated speed m/s | was_moving | published bodies |
|---|---|---|---|---|---|
'''+ '\n'.join(table)+'''

After latch, no cluster renews `last_center` beyond 293.7. Raw ring support permits surface-only retention at 293.9–294.4 and halves vx/vy repeatedly (speed .075258 then .037629, etc.); body stays published because latch persists below motion threshold. Final short occlusion grace keeps it through 294.7; it expires at 294.8. `matched_this_scan` can be true for a synthetic retained history point, so table requires actual cluster match before labeling a row `pair`.

## Other branches: observed, not latch cause

Within .8 m of known box and after structural exclusion: 43 pair observations; 6 single-leg observations; 2 body-arc observations; 1 proxy fallback. Body arcs occur at 285.6 and 296.0; singles at 295.8,296.1,296.2,338.2,338.4,338.5; proxy fallback at 338.7. These branches do not produce another published body/latch in replayable bag interval. First raw accepted near-box hypothesis is body arc at 285.6; first published false body remains 293.7.

## Evidence and bounded implication

`static_box_raw_report.json`: coverage, fidelity, latch/full history and missing headers. `static_box_raw_frames.json.gz`: every replayed frame, near-box raw cluster branch and inlier supports. `static_box_raw_evidence.json`: compact causal window and exact branch occurrences. `static_box_raw_replay.py`: runnable original-algorithm replay; `static_box_raw_analyze.py`: assertion-based fidelity check and report generator.

Run from ROS2 workspace:

```bash
source /opt/ros/jazzy/setup.bash
python3 outputs/dynamic_avoidance_20261102/implementation/static_box_raw_replay.py
python3 outputs/dynamic_avoidance_20261102/implementation/static_box_raw_analyze.py
```

Both checks pass for recorded evidence. Principal decision should address unstable representative geometry and discrete body-coverage onset. Future all-unconfirmed-cluster body envelope remains a hypothesis needing separate design and collision-risk checks. No corner filter, motion threshold tuning or behavior change proposed here; current evidence does not establish a safe box/person classifier.
'''
(out/'static_box_raw_diagnosis.md').write_text(text)
print('PASS: exact body count/positions + track payload on',r['replayed_frames'],'headers; one latch',t)
