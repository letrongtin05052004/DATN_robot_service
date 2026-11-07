# Task3 — dev_fitted_cv isolation condition

## Scope
- `scripts/dynamic_speed_guard.py` — added `dev_fitted_cv` opt-in flag; default path restored.
- `tests/check_dynamic_scenarios.py` — smoothing gates pinned to flag=True; new default-path regression + node default-off guard.

No other files touched/reverted.

## Behavior
- `Tracker(dev_fitted_cv=False)` (default, node default): published `x/y` = raw last observed center; velocity = plain 1s OLS slope with EMA `.5`, no slope-uncertainty shrink.
- `Tracker(dev_fitted_cv=True)`: variance shrink + fitted current position (`mx-vx*mt`) as before.
- `main()`: `tracker=Tracker(dev_fitted_cv=bool(n.declare_parameter('dev_fitted_cv',False).value))`.
- Unchanged: 1s window, EMA .5, .40/.42 raw association, `.4s` track survival, `.8s` renewal gate, concave/box/leg classification, body envelope, imminence limits.

## RED (before production edit)
`python` check → `Ran 103 tests`, `FAILED (failures=1, errors=4)`:
- 4 errors: `Tracker(dev_fitted_cv=True)` did not accept keyword (3 `TrackerSmoothingGate` runs).
- 1 failure: node source missing `declare_parameter('dev_fitted_cv',False)`.
- New default-path regression failed on position/velocity (flag branch unconditional).

## GREEN (after edit)
`python` check → exit 0: `Ran 103 tests OK` (main suite), `Ran 10 tests OK`, `Ran 31 tests OK`.

New regressions:
- `TrackerDefaultPath.test_default_tracker_keeps_raw_center_and_unshrunk_ols_velocity`: default output position `== last noisy raw center`; `vx≈.4` OLS (delta .05), `vy≈0`, and default `|vx|` exceeds flag=True by `>.1` (shrink detected).
- `TrackerDefaultPath.test_dev_fitted_cv_is_off_by_default_in_node`: source guard on default `False`.
- `TrackerSmoothingGate.run_track`: explicitly `Tracker(dev_fitted_cv=True)`; 3 thresholds unchanged.

## Concerns
- Default-off restores prior shipped behavior, including known slow-lateral bias; dev flag not runtime-validated.
- No runtime/Gazebo validation performed in this task; no release claim. Launch/YAML mapping of `dev_fitted_cv` remains root/runtime owner's scope.
- Default path keeps raw-center publication, so published body point is noisier than fitted; downstream `was_moving`/envelope logic unchanged.
