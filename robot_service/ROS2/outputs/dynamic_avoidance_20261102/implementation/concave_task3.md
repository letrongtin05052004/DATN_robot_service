# Task3 concave body-fit guard — TDD report

## Change
`scripts/dynamic_speed_guard.py`, `clusters()` only:
- `accepted=None;concave=False`.
- Valid body circumfit `.12<radius<.40` and `residual<.025`:
  `concave=math.dist((x,y),origin)<=math.hypot(sum(xs)/len(xs)-origin[0],sum(ys)/len(ys)-origin[1])`.
  Accepted only when `not concave`.
- Both later fallbacks (`leg_surfaces`, `.22` proxy) require `accepted is None and not concave`.
- Unchanged: direct leg branch, `rectangular_corner` thresholds, `was_moving`, body `.80`, TTL, guard speed, collision scoring.

## Tests added (`tests/check_dynamic_scenarios.py`, class `ConcaveBodyFit`)
- Captured 31-frame `tests/fixtures/static_box_return_scan.json` replay: tuple points, `clusters(points,origin)`, `Tracker.update(t,centers,points,origin)`, emulate main `was_moving` rule (`age>.45 and .15<speed<1.2`); assert no track ever `was_moving`.
- True `.22` front arcs, spans 60/90/120/180°, noise `.003`, 5 seeds, 5 sensor rotations plus translation: center recovered within `.08`.
- Concave body arc whose fit center is closer to sensor than visible centroid: rejected.
- Existing true-leg/body tests kept; two old body arcs used default origin `(0,0)` on the far side of the circle, physically concave from that sensor. Passed sensor-side origin `(2.,5.)` without changing center/tolerance assertions.

## RED
```
FAIL test_captured_static_box_return_never_promotes_a_person ... AssertionError: True is not false : 242.2
FAIL test_concave_body_arc_center_closer_to_sensor_is_rejected ... [(5.000782,-0.999285)] != []
Ran 98 tests ... FAILED (failures=2)
```
Original also promotes at 242.3/242.4/242.5 per fixture replay; first failure at 242.2.

## GREEN
`run_check python`:
```
Ran 98 tests ... OK
Ran 10 tests ... OK
Ran 31 tests ... OK
exit_code 0
```

## Concerns / skipped
- Narrow proof is the captured box replay plus synthetic arcs; no new Gazebo runtime claim.
- Full raw-record replay prototype counts (original 4 false, visibility-only 37 false, visibility+no-both-fallback 0 false) were not re-run here.
- No margin term on concave comparison (per approved prototype). Add only if a true front-arc capture ever flips sign.
- Existing far-side arc tests were made sensor-consistent; they were physically impossible visible surfaces under the new origin-aware rule.
