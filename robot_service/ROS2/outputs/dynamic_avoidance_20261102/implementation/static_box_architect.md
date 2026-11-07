**Verdict:** Yes. This is a safe minimal fix, and it is better than deleting `was_moving` or shrinking the body. Both of those would break the real stopped-person requirement. The false person starts at classification: a box facet passes as a curved surface. Fix it there.

**Why the asymmetric rule cannot eat a person.** For a true circle of radius r, a right angle at `b` is only possible when `a` and `z` span a diameter (Thales).
- A 0.035/0.14 split has hypotenuse about 0.144. On r ≥ 0.072 the chords are then near-antiparallel, so `|cos|>.3` rejects it.
- Legs (r=0.067) cannot produce a facet ≥ 0.14 at all, because 2r = 0.134.
- On large circles the long facet's sagitta is 0.017 at r=0.22 and 0.0099 at r=0.25. That is near the 0.012 limit, but the cos gate already rejects first.
- Noise only increases `e1`/`e2`, so it pushes toward rejecting the corner, not toward accepting it.

**Exact change**
```python
def rectangular_corner(part):
    if len(part)<7:return False
    a,z=part[0],part[-1]
    # ponytail: asymmetric facet rule; a short facet (>=2 gaps) counts only
    # beside a >=.14m facet that no leg (2r=.134) or body arc can produce.
    for i in range(2,len(part)-2):
        b=part[i];u=(b[0]-a[0],b[1]-a[1]);v=(z[0]-b[0],z[1]-b[1])
        lu,lv=math.hypot(*u),math.hypot(*v);lo,hi=min(lu,lv),max(lu,lv)
        if not (lo>=.07 or (lo>=.035 and hi>=.14)):continue
        if (lu<lv and i<3) or (lv<lu and len(part)-1-i<3):
            if lo<.035:continue          # 3-return facet only via asymmetric path
        if abs((u[0]*v[0]+u[1]*v[1])/(lu*lv))>.3:continue
        e1=max(abs(u[0]*(p[1]-a[1])-u[1]*(p[0]-a[0]))/lu for p in part[:i+1])
        e2=max(abs(v[0]*(p[1]-b[1])-v[1]*(p[0]-b[0]))/lv for p in part[i:])
        if max(e1,e2)<.012:return True
    return False
```
Simpler equivalent: drop the second `if` and keep only the `lo/hi` gate. The `.07/.07` symmetric case with i=2 is still a 3-point facet with ≥ 0.07 length, which is harmless. I'd take the simpler version.

Keep `len<7` and the 40-point cap. Cost stays O(40²) per cluster.

**Test priorities (one test file, plain asserts or gtest-py):**
1. Noisy-L seeds 0/7/8 give `rectangular_corner` True, and `clusters` no longer emits (2.0075, 3.158).
2. Thales sweep: true circles r ∈ {.045, .067, .10, .22, .25, .30, .40}, arcs 60–180°, noise .003, 20 seeds. Assert `rectangular_corner` is False on every one. This is the invariant that matters, more than the hand-picked cases.
3. Curved leg .067 and body .22/.25 still produce a center through `clusters`.
4. Replay regression: `Tracker` fed box scans with the robot moving outbound, then stationary. Assert no track ever gets `was_moving`. That covers the actual runtime chain: box centroid jitter of about 0.17 m/s crosses 0.15, sets `was_moving`, the 0.22 surface ring retains the track, and the 0.80 `body_cloud` makes the start occupied.
5. Timing: worst case 40-point cluster under the existing bound.

Report the 7/28 noisy boxes that still leak. If they are mostly 2-facet-short, accept them for now. If they come from round-corner rendering, that is a separate rule; don't widen this one.

**Static 0.0397 m gap: don't touch `critical_clearance`.** `AdamPredictiveCritic` scores tracks only, and the box is not a track. Static clearance belongs to `CostCritic` plus inflation. Check in this order:
1. Does the box actually appear in the local costmap obstacle layer at the passing moment? Check marking range and the scan height/voxel layer.
2. `CostCritic` `consider_footprint: true`. With it false, a circle approximation of the 0.54×0.52 rectangle under-penalizes corners.
3. `inflation_radius` ≥ inscribed radius + 0.10, and `cost_scaling_factor` set so the cost at a 0.10 gap is ≥ `near_collision_cost` territory. Compute it from `253·exp(-k·(d-inscribed))`, not by trial.
4. Only then raise `CostCritic` `critical_weight`/`near_collision_cost` if the logged best-trajectory min footprint distance is still under 0.10.

Skipped: a generic static-gap metric in the custom critic. Add it only if steps 1–4 can't hold 0.10, because it would duplicate the costmap.