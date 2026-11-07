## Critique

1. **Root cause is model selection, not thresholds.** In `leg_surfaces`, a flat facet of chord `c` differs from the `r=.067` circle by at most the sagitta `r-√(r²-c²/4)`. That is ≈.013 at c=.08, which is inside the `.018` inlier band and passes `residual<.009`. So any short noisy facet "fits" a leg. Two facets meeting at a box corner sit .12–.32 apart, which yields two legs and one false pedestrian.
2. **`rectangular_corner` is the wrong gate in the wrong place.** It runs once, before fitting, on the whole (maybe downsampled) part. It uses the raw endpoints `part[0]`/`part[-1]` as line anchors, so endpoint noise or clutter kills it. It also needs `len>=7` and the `lo/hi` face guards. It never sees the inlier subsets that `leg_surfaces` actually accepts. Your raw false corner is exactly that bypass.
3. **The `.1523` vs `.15` result is a symptom.** The facet-fit center jitters as the incidence angle changes, and OLS turns that jitter into speed. Raising `.15`, adding debounce, or shrinking radii would hide this case but not the class of failure.
4. **Do not widen `rectangular_corner`.** The ponytail note is right. The fix belongs where the false hypothesis is created: on the inlier sets.

## Invariant

A cylinder hypothesis is evidence of curvature only if a straight line cannot explain its inliers within sensor noise.

A box corner has these properties:
- Both "arcs" are line-explainable: TLS max residual is at or below noise.
- The two lines are near-orthogonal: |cos| < .3, the same bound `rectangular_corner` already uses.
- Their intersection lies at the adjacent inlier ends, so the facets share a vertex.

Two legs fail at least one of these. The legs are separate convex bodies with a gap, and the two chords do not meet at a common vertex. A single-leg hypothesis is untouched, so no fixture that depends on occluded single legs changes.

Reject a pair only when all three conditions hold. This is a conjunctive, geometric rule, which is the minimal blast radius.

## Patch (`leg_surfaces` only)

```python
def _tls(pts):
    """Total-least-squares line: (centroid, unit direction, max perpendicular residual)."""
    n=len(pts);mx=sum(p[0] for p in pts)/n;my=sum(p[1] for p in pts)/n
    sxx=sum((p[0]-mx)**2 for p in pts);syy=sum((p[1]-my)**2 for p in pts)
    sxy=sum((p[0]-mx)*(p[1]-my) for p in pts)
    t=.5*math.atan2(2*sxy,sxx-syy);d=(math.cos(t),math.sin(t))
    return (mx,my),d,max(abs(d[0]*(p[1]-my)-d[1]*(p[0]-mx)) for p in pts)


def _facet_corner(s1,s2,noise=.012,gap=.03):
    """Two inlier sets explained by orthogonal lines meeting at a shared vertex."""
    (c1,d1,r1),(c2,d2,r2)=_tls(s1),_tls(s2)
    if max(r1,r2)>noise or abs(d1[0]*d2[0]+d1[1]*d2[1])>.3:return False
    den=d1[0]*d2[1]-d1[1]*d2[0]
    s=((c2[0]-c1[0])*d2[1]-(c2[1]-c1[1])*d2[0])/den
    v=(c1[0]+s*d1[0],c1[1]+s*d1[1])
    return min(math.dist(v,p) for p in s1)<gap and min(math.dist(v,p) for p in s2)<gap
```

Inside `leg_surfaces`, keep the inlier point sets (indices refer to `remaining` at the time of the fit):

```python
        center,indices,_=best;found.append(center);sets.append([remaining[k] for k in indices])
        used=set(indices);remaining=[p for j,p in enumerate(remaining) if j not in used]
    if len(found)==2 and .12<math.dist(*found)<.32:
        # ponytail: rejects only orthogonal two-facet corners. Oblique/polygonal
        # facets need the same line-vs-arc test per hypothesis; add when observed.
        return [] if _facet_corner(*sets) else found
```

Also add `sets=[]` beside `found=[]`.

Notes:
- `noise=.012` reuses the existing `rectangular_corner` straightness bound. It is not newly tuned.
- `gap=.03` is roughly two to three times the scan spacing at 2 m. Verify it against the fixture point spacing rather than guessing.

## Regression check

Add this as a single assert-based file, using the fixtures you already have:

```python
# test_leg_corner.py
from guard import clusters  # adjust module name
box = [...]  # recorded raw scan of staticbox (2,11.025), .4x.32: exact repro points
assert all(abs(g[0]-2)>.25 or abs(g[1]-11.025)>.25 for g in clusters(box)), "box -> pedestrian"
for name,pts,expected in PEDESTRIAN_FIXTURES:  # existing fixtures, unchanged
    assert len(clusters(pts))==expected, name
print("ok")
```

## Before any "complete" claim

This is not complete yet. Run these in order:

1. Run the regression above on the exact raw-scan repro. Every existing pedestrian fixture must stay green.
2. Re-run the OLS path on the repro. Confirm the box no longer produces a group at all; do not settle for a lower speed.
3. Do a runtime pass with the full original CV + MPPI stack. Confirm no `StartOccupied`/Home205 at the box, and that a pedestrian crossing near the box still triggers `SpeedLimit`.
4. Check the timing of `_tls` on the 40-point cap. It is O(n) per accepted pair and adds negligible cost to the O(n³) fit, but measure it.

Skipped: a per-hypothesis line-vs-arc test, which would cover oblique or multi-facet boxes. Add it if a non-orthogonal facet false positive shows up.