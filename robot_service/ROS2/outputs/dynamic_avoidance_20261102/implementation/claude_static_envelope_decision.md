# Verdict: approve offline candidate, with three guards

Approve offline comparison first. Do not ship as written ("every track"). Three concrete holes need fixing first.

## Counterexamples to "publish every track"

1. **Cap truncation can drop a real human.** `body_cloud.cells[:40]` truncates in `tracker.tracks` order. That order is fresh centers first (residual-sorted), then retained tracks. Today only latched tracks compete for the 40 slots. With all tracks, clutter clusters can push a latched, stopped, wall-retained human (a retained track, so appended last) past index 40. That is a protection loss. **Fix:** emit latched tracks first.
2. **No escape mask on the body layer.** Forecast cells skip `<.38` around the robot. Body cells are LETHAL with no mask. Today that is safe because latched humans have already been seen moving at a distance. An unlatched track for unmapped geometry beside the robot (box, chair, a cluster born while passing) puts a LETHAL disc on the footprint. Planner and MPPI then see the robot in collision, which triggers recovery or abort. That is a new failure mode, not a ghost-corner annoyance.
3. **Single-frame noise.** A track born from one spurious cluster becomes a LETHAL .4 disc for up to TTL .6 s. In a narrow corridor that blocks the plan and causes a stall or replan storm. It also yields no safety gain, because noise is not a body.

## Rule (freshness + association, using existing fields only)

Publish a non-latched track only if:
- the centre was observed in this scan (`track['last_center']==t`, so no retention renewal), and
- it has at least 3 associated points (survived 2 associations, about .2 s at 10 Hz).

Do not use age ≥ .45. It costs about .45 s of the 1.6 s lead for no proof benefit. Also skip non-latched bodies whose disc would overlap the robot. Raw obstacle layer still marks that geometry physically.

```python
        body_cloud=GridCells();body_cloud.header=cloud.header;body_cloud.cell_width=.80;body_cloud.cell_height=.80
        bx,by=base.translation.x,base.translation.y
        # Latched humans first: the 40-cell cap must never evict them.
        latched=[k for k in tracker.tracks if k.get('was_moving',False)]
        # ponytail: unlatched = fresh (centre seen this scan) + >=3 associations,
        # not overlapping robot (.4 body + ~.35 footprint). Raw layer still marks
        # near geometry. Upgrade: semantic filter once single-LiDAR proof exists.
        early=[k for k in tracker.tracks if not k.get('was_moving',False)
               and k.get('last_center')==t and len(k['points'])>=3
               and math.hypot(k['x']-bx,k['y']-by)>.75]
        for track in latched+early:
            body_cloud.cells.append(Point(x=track['x'],y=track['y'],z=0.))
```

The CV message, forecast, OLS/EMA, latch, `tracks_pub` and layer are all unchanged. The diff is body publication only.

## Offline gates (exact raw fixture, no tuning)

Your gates:
- No formerly covered return lost.
- All old bodies covered.
- CV payload and IDs byte-identical.
- No nonfinite cells.
- No cell older than the existing TTL.

Add these:
- **a)** Every latched body appears every frame it did before, including when more than 40 candidates exist. Synthesize 45 clutter clusters plus 1 latched human and assert the human cell is present.
- **b)** No published body within .75 m of base unless latched.
- **c)** Report, without gating, the first-body-publication time for the false box pair versus 293.7. Expect about 292.3.
- **d)** Report the count of published early cells per frame on the full 1955 run as a ghost metric.

One check to leave in the test file:

```python
# self-check: latched human survives cap
tr=[{'was_moving':False,'last_center':0.,'points':[0]*3,'x':5+i,'y':0} for i in range(45)]+[{'was_moving':True,'x':9,'y':9}]
latched=[k for k in tr if k.get('was_moving')];early=[k for k in tr if not k.get('was_moving') and k.get('last_