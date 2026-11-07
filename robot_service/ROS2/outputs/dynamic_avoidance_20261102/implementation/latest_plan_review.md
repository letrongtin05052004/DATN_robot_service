# Independent latest-plan measurement review

Status: **PASS after review fix.** No source edits by reviewer. Prior v2 and ongoing noise results remain FAIL; this review makes no acceptance claim for either.

Reviewed changed `scripts/test_dynamic_navigation.py`, `tests/check_dynamic_scenarios.py`, outputs-only `static_speed_runner.py` and existing runner check; compared saved before sources, `latest_plan_measurement.diff`, RED/GREEN logs and straight-window diagnosis.

## Verified

- TDD evidence: `latest_plan_red.log` reports six expected `unexpected keyword argument plans` errors before feature; initial GREEN reported144 tests OK; final `latest_plan_green.log` reports146 tests OK in9.571s. `latest_plan_review_red.log` captures failing degenerate-plan and invalid-container regressions before review fix. No redundant full-suite run by reviewer.
- Reviewer independently ran initial seven and final nine `LatestPlanSpeedAudit` tests: PASS. Scenarios cover lower-to-upper replanning; no future receipt/header use; same-leg/map filtering; no-plan after startup; startup overspeed; malformed timestamps; legacy default; equal-receipt latest observed ordering.
- Actual runner `on_plan` callback executed from its AST with receipt12.5 and header12.2. It records independent finite numeric times from clock/message, index, phase, map points; after_goal ignored. Callback registration and finalization integration inspected directly: rows carry matching leg phase; runner passes same-leg map plans to actual `speed_audit`.
- Optional `plans=()` preserves old behavior. Independent comparison against saved prechange function on10 representative cases gives exact return equality (normal, no rows/path, invalid/default restart grace, overspeed, crawl, yaw offset, nonfinite row time, goal approach).
- Latest eligible plan maximizes receipt time, then observed input index; receipt<=odom time and header<=odom time checked separately. No use of world truth. Plan header time does not override receipt order. Both `map` and `/map` accepted.
- Missing eligible plan during existing1.5s startup gives no aligned/straight coverage, but overspeed and all original checks still execute. Missing eligible plan after startup adds `speed_data`.
- Diff leaves all geometry/speed/phase thresholds and exemptions intact: .05m cross/chord, .1rad heading, .6 overspeed, .3 crawl, .5 straight speed,3s window, existing start/goal/brake/turn/restart handling. Geometry source alone changes in explicit plan mode.
- Historical artifacts lack header timestamps; new path-mode schema appropriately cannot retroactively certify those runs. Existing dynamic collector still uses legacy mode intentionally; change scoped to static runner.

## Review fix verified

Initial finding: two identical map points gave `_path_ref=None` after startup, yet omitted `speed_data`. Audit still failed heading/straight_window; no false acceptance occurred. Implementer added RED regression and minimal fix: after startup, missing usable reference adds `speed_data`. Short remaining chord near goal remains a geometry limitation, not missing-reference data error. Invalid plans containers now fail `speed_data` without crashing. Final nine targeted feature tests independently PASS.

Durable runner check now executes actual `on_plan` AST callback and actual `plan`/`plans`/`audit` assignments, asserts row-phase wiring, independent receipt/header/index, same-leg filtering and selected audit metadata. `latest_plan_runner_green.log`: all three check groups PASS, including preexisting error-preserving cleanup checks. Full146-test GREEN supplied by implementer and inspected; reviewer did not rerun redundant suite.

No remaining blocking findings. Prior v2 and ongoing noise FAIL labels remain unchanged; no saved historical acceptance artifacts rewritten. This is measurement infrastructure approval only, not speed, navigation or product acceptance.
