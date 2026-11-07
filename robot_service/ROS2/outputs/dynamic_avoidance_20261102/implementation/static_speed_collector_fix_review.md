# Independent collector fix review

SPEC: FAIL (one residual evidence/finalization defect from previous finding3)
QUALITY: FAIL pending bounded fix below

Scope: read-only review of `static_speed_fix_lead.diff`, current `static_speed_runner.py`, `check_static_speed_runner.py`, previous `static_speed_review.md`, unchanged `speed_audit`. No code edits, simulation, goals, or test execution. Lead's actual helper RED→GREEN and py_compile results are supporting evidence; no independent execution claimed. New authorized1.5s restart-after-genuine-turn gate intentionally outside this review; current runner still imports unchanged old gate.

## Corrected and accepted

- `command_at` uses latest retained receipt<=odom stamp and age<=.15; delayed odom cannot inherit future command. Unavailable command remains conservative None; selected timestamp/age retained.
- Actual odom/base_footprint contract enforced; finite positive stamp, no future relative callback clock, finite planar twist and strict per-leg monotonicity checked. Invalid rows retained, errors invalidate coverage. Updating previous stamp even on rejected row cannot cause false PASS because recorded errors already fail leg.
- `coverage_ok` validates explicit completed interval, finite bounds, nonnegative head/tail and positive bounded gaps. Both legs are unconditionally inserted by fixed two-leg loop, so `all(...)` cannot become vacuously true in current code. Missing second leg fails coverage.
- Exact-stamp TF remains correct. Successful artifact preserves raw rows, leg boundaries, command associations, per-leg TF exceptions and raw failed-row association. Helper check executes actual imported production helpers, not copied predicates.

## Complete bounded remaining fix list

1. **P2 — Put all finalization behind protected raw checkpoint and cleanup; replace final speed artifact atomically.** Current lines336–349 write control artifact and compute clearance before `try`line350 and before raw checkpoint353. A control-file write error or clearance exception exits outer finally before raw evidence is saved and before ROS/Gazebo cleanup432–435. This leaves prior finding3 unresolved. Further, line419 overwrites checkpoint using ordinary `write_text`; interruption/serialization or disk write error can truncate the only raw artifact, defeating intended preservation. Minimal change: enter finalization try/finally before incidental control/clearance writes; checkpoint raw/errors first; write completed speed artifact through temporary file plus replace (same pattern already used by `save`). Cleanup must execute even if any checkpoint/output/clearance/audit/save operation fails. Ensure failure summary remains all_speed_pass=false; do not claim successful evidence when persistence failed. Full guarantee under disk failure impossible, but preceding good checkpoint must not be destructively replaced.
2. **P2 — Extend existing small check for finalization failure path and last requested edge cases.** Current helper check lacks requested both-leg aggregation case and explicit negative/tail>.15/nonfinite-time counterexamples. Current fixed loop itself guarantees both legs, so missing aggregation test is coverage gap, not demonstrated false PASS. Add minimal checks against actual helper/aggregation code; include failing final output/control write or audit exception demonstrating raw checkpoint retained and cleanup reached. No ROS launch, framework or new gate behavior needed. Preserve existing RED→GREEN evidence and rerun one check after finalization change.

No further independent collector blocker found in bounded review. Nonfinite TF-derived geometry already fails existing speed_audit's finite-input guard; missing/short plan prevents required straight window PASS. Full runtime MPPI parameter capture remains useful A/B provenance, not newly invented prerequisite for fixing collector's four original findings.

New restart gate must receive separate spec/tests: actual measured near-zero translation with commanded turn, bounded verified interval, one1.5s window on turn exit, no repeating crawl exemption, reset across legs/clock rewind, no effect on box crawl or overspeed. This review does not approve its unimplemented behavior or authorize goals.

## Finalization rereview (follow-up)

Raw checkpoint now precedes incidental work, protected finally always executes for persistence/derived-output errors, and `write_speed` uses temp+replace. Actual AST-based injected failure check exercises production outer-finally and writer; prior good checkpoint survives serialization failure. These two defects closed.

One residual same-contract ordering issue: completed `_speed.json` can become all_speed_pass=true at line424 before trajectory persistence and `save()`. If either following operation raises, report is changed to false but speed artifact remains true. Original request explicitly required audit/save failure to preserve fail-closed raw evidence. Move completed speed write after trajectory+save (keeping false checkpoint until other persistence succeeds), or write false summary in failure handler. No new gate/collector scope. Tail/nonfinite and both-leg extra checks omitted from extension are nonblocking here: coverage predicate and unconditional two-leg loop directly enforce those conditions.

## Final verdict after `static_speed_finalize_last.diff`

SPEC: PASS
QUALITY: PASS

Actual source now persists trajectory and summary before completed atomic speed replacement. Failures during prior work retain false raw checkpoint; writer failure preserves prior checkpoint and triggers false report summary. All four original bounded findings closed. Lead reports fresh helper/failure checks and py_compile PASS; review verified final diff/source, without running code or simulation. Collector approved for baseline measured evidence capture under current unchanged gate. This is infrastructure approval only, not navigation speed acceptance. Separate turn-restart gate remains unimplemented/unreviewed.
