# Task3 report — guard cap headroom

## Scope
Files touched (only):
- `tests/check_dynamic_scenarios.py`
- `scripts/dynamic_speed_guard.py`

## Change
`risk_limit` steering caps gain headroom so MPPI normal steering minimum (0.3) can track the cap:
- `close_steer` (distance < 1.4): `.30` -> `.35`
- `approach_steer` (distance < 2.6): `.40` -> `.45`
- `early_steer` (else): `.50` unchanged
- `imminent_intersection`, `imminent_close_body` `.001`, distances, TTC windows, transverse gates, `own_t`/`own_miss` thresholds: unchanged
- body envelope, prediction cells, footprint, collision scoring, tracker, limiter: unchanged
- no new config, no dependency, no new abstraction, no deadband

2 production literals edited. Docstring "Caps are 0.3..0.5" still true.

## TDD
RED: updated existing cap assertions first (`.30`->`.35` in `test_close_person_keeps_steering_speed_instead_of_premature_stop` and `test_early_crossing_brake_does_not_disable_oncoming_steering`; `.40`->`.45` twice in `test_crossing_and_opposing_limits`).
`run_check tuning` -> 3 failures, actual still `.3` / `.4`, exit 1.

GREEN: after 2 literal edits, `run_check tuning` -> 78 tests OK, exit 0. `run_check python` -> 78/10/31 tests OK, exit 0.

Imminent tests left unchanged, already cover both stop modes:
`test_imminent_crossing_brakes_before_body_is_already_close`, `test_yield_remains_when_robot_has_braked`.
`AdvisoryLimiter` continuity test untouched (it asserts limiter behaviour on an arbitrary `.3` target, not the cap value).

## Concerns
- **Headroom only, not acceptance.** Runtime round5 measured current `.3` cap -> `.196` min actual, closest passing `.329` (gap `.310`). Cap `.35` gives tracking headroom above MPPI's `.3` minimum but does not by itself prove MPPI stops slowing into the cap; must be verified by runtime trial.
- Slower approach/close caps raise clearance risk slightly versus `.30/.40`; raw collision monitor and footprint are unchanged and remain the stop authority.
- No stopping-distance guarantee invented. Moving-human relative braking still needs runtime validation; all physical stop thresholds/modes remain `.001`/unchanged.
- Not a regression relaxation: `speed_audit` thresholds, crawl exceptions and conflict classification untouched.
