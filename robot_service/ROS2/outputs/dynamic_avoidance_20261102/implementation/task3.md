# Task3 — Remove dev_fitted_cv experiment (unused-code cleanup)

## Scope
Owned files only:
- `scripts/dynamic_speed_guard.py` (production)
- `tests/check_dynamic_scenarios.py` (tests)

No other files touched. No Git, no simulation, no spawn, no thresholds relaxed.

## Archive vs released algorithm (explicit)
**Archived / released-blocked experiment (REMOVED from production):**
- `Tracker(dev_fitted_cv=True)` opt-in path: 1s CV OLS with slope-uncertainty shrink
  (`v *= v²/(v²+4·ev)`) and fitted current position (`track['x'],track['y']=mx-vx*mt,my-vy*mt`).
- `Tracker.__init__` `dev_fitted_cv` parameter and `self.dev_fitted_cv` property.
- ROS parameter declaration `n.declare_parameter('dev_fitted_cv', False)`; `tracker=Tracker()` now takes no params.
- `TrackerSmoothingGate` test class (3 tests): straight-gait fitted-position, real-crossing bounded lag, walk-then-stop overshoot.
- `test_dev_fitted_cv_is_off_by_default_in_node` source-assert test.
- Rationale recorded: experiment did not fix primary speed and attenuates slow motion; release blocked.

**Released algorithm (UNCHANGED):**
- Raw cluster centre `track['x'],track['y']=x,y` (default path).
- Plain 1s-window OLS velocity + EMA `.5` (`track['vx']=.5*track['vx']+.5*vx`, same for vy).
- Raw-points association, candidate de-dup `.42`, association gate `.40`/`.4s`.
- Concave-surface rejection (center-closer-to-sensor rule) unchanged.
- Body envelope `body_cloud.cell_width=.80` unchanged.
- TTL/retention: `.4s` occlusion window, `.8s` surface-support cap, `.45s` motion confirm, `.6s` forecast — unchanged.
- `risk_limit`, `AdvisoryLimiter`, `clusters`, `leg_surfaces`, `rectangular_corner` — unchanged.

Archive location: ROOT archived the experiment separately; this task only deletes it from production/tests.

## TDD
No RED required (unused-code cleanup, not a feature; user directive).
- Baseline GREEN before edits: 111 tests OK.
- Edits: remove param/property/conditional block/ROS param; delete 3 gate tests + dev source-assert test; retain `TrackerDefaultPath` as default-only (raw center + unshrunk OLS asserts, no dev-instance comparison).
- After GREEN: 107 tests OK (111 − 4 removed). Remaining concave fixture, static-box-return-scan, real-crossing, risk-limit, body/TTL tests all pass unchanged.

## Concerns
- Root owns launch files that may still pass `dev_fitted_cv`; those must be reverted separately (out of my ownership). Production node now ignores/does not declare the param.
- `TrackerDefaultPath` no longer proves the removed variant differs; it only pins released default behavior (intended).
