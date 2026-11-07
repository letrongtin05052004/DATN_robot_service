# Task1 fix report: crossing-axis acquisition gate + observed-line overshoot

## Scope
Owned files only. No config, no physical cost, no sim, no robot commands.
- src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp
- src/adam_corridor_controller/src/predictive_critic.cpp
- src/adam_corridor_controller/test/test_predictive_gap.cpp

## TDD
RED: added `PassingAxis.AcquisitionAxisMustFollowPlannedPathChord` and
`PassingOvershoot.ObservedBodyLineIgnoresLateralVelocityForecast` first.
`run_check cpp` failed to compile with undefined `passingAxisAligned` /
`passingObservedOvershoot` (exit 2). Header impl added after RED evidence.
One RED test assertion corrected during GREEN: original forecast-gap probe used
vy=.08, whose 2.4s lateral offset (.192m) stays inside the .26m body half-width,
so predictedGap was identical; changed to vy=.5 to actually exercise the
forecast term. Production behavior unchanged by that test edit.

GREEN: `run_check cpp` exit 0. 42 tests, 0 failures
(test_predictive_gap 25, test_corridor 13, test_prediction_layer 1).

## Fix A: acquisition axis must align with planned corridor chord
- New `passingAxisAligned(ax,ay,tx,ty)`: false on zero norm; true iff
  dot/(|a||t|) >= .7.
- `predictive_critic.cpp` path chord now uses
  `min(size-1,30)` (~1.5m) instead of index 5 (~.25m curved start), for both
  the alignment gate and the stopped-body forward fallback.
- `corridor_axis` lambda: moving body (speed >= .15) whose `passingAxis` result
  is not aligned with that chord returns {0,0}. Zero axis fails the existing
  `cr!=0.||sr!=0.` acquisition condition in the non-matched branch, so a
  crossing body keeps gap cost only.
- Committed subjects unaffected: matching still overwrites cr,sr from the
  frozen `matched->cr/sr` after `corridor_axis`, and committed gate path is
  unchanged (`passingCorridor(..., committed=true)`).
- `oncomingCorridor` heading>.05 yaw gate untouched.

Tests: crossing axis north (0,-1) vs west path (-1,0) rejected (no yaw input,
so a diagonal ego heading cannot admit it); oncoming west axis vs west path
with .15m north drift passes; zero path and zero axis reject.

## Fix B: overshoot against observed body line, not future body position
- New `passingObservedOvershoot(dx,dy,cr,sr,side,lane=.75)` =
  `passingOvershoot(side*(-sr*dx+cr*dy),lane)`; formula shared by runtime and
  test.
- Runtime horizon loop keeps `lateral_i` (future body line) for
  `passingHeadingPenalty`, unchanged, but overshoot now uses
  `passingObservedOvershoot(trajX-px, trajY-py, cr, sr, side, lane)` where
  px,py are the age-compensated observed body position. Synthetic lateral
  velocity over the horizon no longer inflates the normalized overshoot.
- Fixed .10m normalization, finite squared penalty, endpoint future-body
  side cost and forecast gap cost unchanged.

Tests: parallel lane .75 with sample .115m past the lane -> 1.15 normalized at
any horizon point; at-lane sample -> 0; mirrored side -> 1.15; predictedGap
still varies with lateral velocity.

## Limits
No sim run in this task. Runtime performance and end-to-end behavior on round8
logs are unproven; only unit/regression evidence above.
