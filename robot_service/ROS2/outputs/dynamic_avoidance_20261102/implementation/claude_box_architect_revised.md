**Critique**

- `rectangular_corner` misses because `e1/e2` use max deviation `<.012`. Fixture scatter on the `x≈6.20` and `y≈-0.69` facets is about ±.015, so the corner test can never pass on this box. It is noise-intolerant by construction. Widening it would be blind tuning, so leave it as is.
- `leg_surfaces` accepts an r=.067 circle tangent to a flat line. The `.018` inlier band holds every return within about ±.05 of the tangent point, which is 23–27 of 40 points. Residual and inlier count cannot separate a flat facet from an arc at this noise level.
- Orthogonal-TLS failed for a structural reason, not a numeric one. In 1075.0–.5 both false legs are tangent to the same facet. In 1075.6+ one leg is tangent to each facet, and the corner between them points toward the sensor.
- Index-gap "bridge" checks fail too. In 1076.1 the two supports share index 18, so there is no index gap to test. The bridge must be defined by bearing, not by scan index.

**Invariant (from geometry, not tuning)**

Take two convex cylinders of radius r=.067 with centers d apart, d>.12. Between their sensor-facing apexes, along any bearing, the scan must do one of two things:

1. **Gap:** show no in-cluster returns (background lies beyond the `.16` split), or
2. **Notch:** show a return deeper than the apex chord by at least `r - sqrt(r² - (d/2)²)`, which is ≥ .037 at d=.12. If the legs touch, the deepest point is their intersection. If they don't touch, the deepest point is the inner limb.

A flat facet puts the bridge returns on the chord. A box corner facing the sensor puts them in front of the chord. Neither can produce a notch.

Acceptance threshold: `.018`. This is the existing inlier band, about half the minimum physical notch, so no new constant is introduced.

Rejecting a pair must return `[]`. Falling back to one leg would revive the false track.

```python
def apex_notch(found,part,origin,r=.067):
    """Max depth behind apex chord of returns between the two apex bearings.
    inf when no return lies between them (physical gap)."""
    ox,oy=origin
    a,b=[(c[0]+(ox-c[0])*r/math.dist(c,origin),c[1]+(oy-c[1])*r/math.dist(c,origin)) for c in found]
    cr=lambda u,v:u[0]*v[1]-u[1]*v[0]
    oa,ob,ab=(a[0]-ox,a[1]-oy),(b[0]-ox,b[1]-oy),(b[0]-a[0],b[1]-a[1])
    sgn=cr(oa,ob);depth=[]
    for p in part:
        op=(p[0]-ox,p[1]-oy)
        if cr(oa,op)*sgn<=0 or cr(op,ob)*sgn<=0:continue
        den=cr(op,ab)
        if abs(den)<1e-12:continue
        s=cr(oa,ab)/den                      # chord hit at s*|op|
        depth.append(math.hypot(*op)*(1-s))  # >0: return behind chord
    return max(depth) if depth else math.inf
```

In `leg_surfaces`, replace the pair line with:

```python
    if len(found)==2 and .12<math.dist(*found)<.32:
        # ponytail: notch>=.018 (inlier band) vs physical min .037 at d=.12;
        # revisit if sensor noise sigma changes.
        return found if apex_notch(found,part,origin)>=.018 else []
```

**Required check: `test_leg_notch.py`**

```python
import json,sys;from guard import clusters,leg_surfaces  # adjust module name
fx=json.load(open(sys.argv[1]))
for f in fx["frames"]:
    pts=[tuple(p) for p in f["points"]]
    assert clusters(pts,tuple(f["origin"]))==[],(f["sim_s"],clusters(pts,tuple(f["origin"])))
print("box ok")
# then run the existing pedestrian pair + single-occluded-leg fixtures unchanged
```

Status: **unproven.** I did not execute this code. These open risks must be checked before any completion claim:

- The `.22` proxy fallback and the 3-point body fit may still fire on the L-shaped box once the leg pair is rejected. The box test above checks this.
- Real walking legs with one partially occluding the other need checking. The occlusion edge should appear as a range jump, which counts as a notch, but the existing pedestrian fixtures must confirm it.
- Runtime replay must reach t=1076.1 with no `was_moving` trigger and no StartOccupied failure.

Skipped: a noise-sigma estimate for the threshold. Add it if a fixture shows the notch landing between .018 and .037.