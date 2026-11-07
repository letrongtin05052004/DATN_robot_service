# Scoped offline v2 gate correction review

SPEC: PASS
QUALITY: PASS

Scope limited to prior missing applicability/sign gates and fixture-builder loss metadata. Read `lead_v2_gate_fix.diff`, actual `check_v2_gate_guards.py`, and preregistered appended interpretation in `leg_center_v2_gate.md`. No replay/tests/build/edits/simulation/agents; candidate product remains unwired. Lead reports fresh actual AST-block check PASS; reviewer did not rerun.

- `motion_opposing` requires moving_frames>0. `motion_crossing` requires both moving_frames>0 and crossing_veto_frames>0. A fixture without required event evidence cannot PASS vacuously.
- Separate component sign gate checks vx and vy whenever OLD*truth>0; rejects NEW*truth<0. It covers slow movers without a new speed threshold; zero NEW is correctly not opposite sign. Existing crossing magnitude>.18 and vector error gates unchanged. Predicate recorded before second-bag judgment.
- Focused checker extracts actual evaluator AST applicability block and per-axis sign For loop. It asserts missing/positive motion/crossing cases, both signs on both axes at small nonzero speed, and zero/same-sign controls. Missing production gate raises at extraction; no copied alternate predicate and no self-catching failure assertion. Extraction fix selecting For executes actual axis iteration.
- Fixture builder no longer hardcodes prior bag loss116. It reads current bag log's final reported cumulative loss field, otherwise None. This is reported transport metadata, not a lossless-capture claim. Existing scan/processed intersection/static-map/missing-frame limits preserved.

Both bounded prior findings closed; no acceptance threshold relaxed or product code changed. This review accepts evaluator corrections, not second-bag result or candidate promotion. First v1 FAIL, same-bag learning leakage, local attributed-return coverage limits and required independent moving+crossing evidence remain binding. No second judgment performed here.
