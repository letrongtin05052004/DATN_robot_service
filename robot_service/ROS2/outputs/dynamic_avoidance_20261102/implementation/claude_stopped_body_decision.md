# Brief: stopped-person native fail, body-disk geometry

## 1. Evidence vs hypothesis

**Proven by arithmetic, offline-reproducible.** The body disk at the logged center exactly predicts the lethal cells.

- Center is (4.5507494977, -.3828778314). `cell_width=.80` is clamped to `body_radius_=.4`.
- `mapToWorld` cell centers sit at x = 1.450 + (mx + .5)·.05 and y = -2.800 + (55 + .5)·.05 = -.025.
- Membership test is dist ≤ .4:
  - x = 4.375: √(.1757² + .3579²) = .3987, inside.
  - x = 4.725: √(.1743² + .3579²) = .3981, inside.
  - x = 4.325 and x = 4.775 are both ≈ .411, outside.
  - That gives exactly 8 cells (mx 58…65, my 55). This matches the replay.
- The counterfactual center (4.35, -.525) is .50 from row y = -.025. The disk reaches only y = -.125, so row 55 would get no lethal cell, and the T0 footprint lower edge (-.029) would stay clear.
- Static, obstacle and inflation layers cannot plausibly produce an exact 8-cell row matching a .4 disk:
  - Inflation writes ≤253.
  - Scan 254 cells sit at leg returns (~y -.45).
  - This is strong but **not proof of exclusivity**. A bag is still needed.

**Still hypothesis.** The center shift comes from single-leg fallback in `clusters()` (`else: groups.append(a)`). Nothing yet shows which branch fired at sim 144.8 and 145.1. An alternative cause is a `leg_surfaces` single fit or an `.12<r<.40` arc fit.

## 2. Proof step before any edit

Capture or replay a bag with `/scan /tf /tf_static /odom /clock /map /dynamic_obstacle_bodies /dynamic_obstacle_tracks /local_costmap/costmap_raw`. Run offline `clusters()` and `Tracker` on the scans in sim [143.5, 145.5].

Log per scan:
- Branch taken: pair, single leg, arc, or proxy.
- Raw leg centers.
- Published center.

Hypothesis confirmed only if:
- At 144.8 the group is single-leg (or a one-leg fit).
- The last pair center is within ~.05 of (4.35, -.525).
- The costmap_raw row-55 cells equal the 8-cell disk prediction, with obstacle layer only (prediction layer disabled in replay) showing none in row 55.

If the branch is not single-leg, stop. The fix below does not apply.

## 3. Minimal fix (only after §2 confirms)

Scope is `scripts/dynamic_speed_guard.py` plus one test file. Public `clusters()` return value, gates (.40, .42, .4s, .8s), OLS window and EMA .5 are unchanged.

```python
def clusters(points,origin=(0.,0.),meta=None):
    ...
    for i,a in enumerate(legs):
        ...
        if matches:
            _,j,b=min(matches);used.add(j);groups.append(((a[0]+b[0])/2,(a[1]+b[1])/2))
            if meta is not None:meta.append((a,b))
        else:
            groups.append(a)
            if meta is not None:meta.append((a,))
    # arc/proxy groups appended earlier: pad meta with None so indices align
```

Simpler alignment: collect leg-derived groups after the arc groups and prefix `meta` with `[None]*len(arc_groups)`. Assert `len(meta)==len(groups)`.

Tracker change, inside `update()` right after a track is matched (`options` non-empty):

```python
legs=meta[k] if meta else None   # k = index of (x,y) in centers; carry via zip
if legs and len(legs)==2:
    track['pair']=(t,tuple((l[0]-x,l[1]-y) for l in legs))
elif legs and len(legs)==1 and 'pair' in track and t-track['pair'][0]<=.4:
    # ponytail: stale-offset bound reuses the existing .4s retention window;
    # add gait-phase model only if fast-walker replay shows drift.
    lx,ly=legs[0];off=track['pair'][1]
    pred=[(px+o[0],py+o[1]) for o in off]   # px,py = CV-predicted center
    d=sorted((math.hypot(lx-q[0],ly-q[1]),n) for n,q in enumerate(pred))
    if d[1][0]-d[0][0]>.05:                 # ambiguous leg identity -> keep raw
        o=off[d[0][1]];x,y=lx-o[0],ly-o[1]
        assert math.hypot(lx-x,ly-y)<=.16+1e-9   # raw leg stays deep inside .4 disk
track['raw']=(t,)+(legs[0] if legs and len(legs)==1 else (x,y))
```

Rules:
- Compensation applies only to an already-matched track, after the same .40 gate passes.
- New single-leg persons stay raw, as today.
- No smoothing. The compensated center is fed into the same `points` history and OLS. The raw leg is kept in `track['raw']`.
- Pair offset ≤ .16 is guaranteed by the pair gate `.12<dist<.32`. So the observed leg is always ≥ .24 inside the published .4 disk. The person cannot be hidden by this change.
- `.05` ambiguity margin is the only new constant. Mark it `ponytail:`.

Skipped: per-leg Kalman, gait-phase offsets, and C++ changes. Add these only if the fast-walker replay shows offset drift.

## 4. Bounded experiment

Run offline replay, old vs new, on the same bag. No sim runs until this passes.

**Metrics per scan:**
- Published center vs last true-pair center.
- Row-55 / T0-footprint intersection (reuse the `replay_costdiag_boundary.py` walk).
- OLS vx/vy series.

**Pass criteria:**
- Stopped segment: body disk no longer intersects T0 footprint at 144.89. Raw leg is inside the disk on every scan.
- Moving segments: |Δv| per scan ≤ .05 m/s vs baseline, and confirmation age is unchanged.
- No track count drop, no new track births.

**Synthetic counterexamples:** one assert-based self-check file, `scripts/test_leg_pair_offset.py`.
1. Fast walker at 1.2 m/s with alternate-leg occlusion every other scan. The track keeps moving and the velocity sign never flips.
2. Walk then stop with one leg occluded. The center converges to the pair center, never toward the robot past the raw leg.
3. Crossing person perpendicular to the corridor. Lateral velocity is preserved (>.18), so `crossing_veto` is still reachable.
4. New person seen with a single leg only. Center equals the raw leg, unchanged from current behavior.
5. Ambiguous leg equidistant from both predicted legs. Raw is used.
6. Two persons .45 apart. The .42 dedupe behavior is unchanged.

Existing tests must pass unmodified.

## 5. Not guaranteed

- Layer exclusivity stays unproven until the obstacle-only costmap replay in §2.
- The CV safety envelope is preserved in formula, not certified. The compensated center changes OLS inputs only when the pair offset is fresh.
- The physical gap claim needs synchronized world poses, which these logs do not have.