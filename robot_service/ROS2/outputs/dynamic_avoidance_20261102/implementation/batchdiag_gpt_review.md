# Independent Stage A diagnostic review

SPEC: FAIL
QUALITY: FAIL

Reviewed `speed_diag_stage_a_brief.md`, `batchdiag_review.diff`, current `src/adam_corridor_controller/src/predictive_critic.cpp`, and existing `predictedGap`/`cruiseCost`. Read-only review; no source edit or simulation. Findings concern new diagnostics only, not existing scoring behavior.

## Required fixes

1. **P1 — Nonfinite raw gaps become valid clearance candidates.** `predictive_critic.cpp:246,257-259,332` initializes both minima to finite `1e9`, then updates only when `gap < minimum`. NaN compares false; positive infinity also does not replace the sentinel. A trajectory containing nonfinite poses/gaps can retain `1e9`, or retain a different finite sample while silently dropping an invalid sample. `isfinite(minimum)` then passes. With finite native cost and sampled speeds >= .30, aggregate CV/held counters can therefore report a qualifying candidate from invalid gap evidence. Track diagnostic finiteness across every sampled pose/time/raw CV and held gap; mark batch invalid if any required input/result is nonfinite. Use a real minimum initializer and a seen-value check rather than accepting a finite sentinel. Keep all existing scoring operations and their order unchanged; only diagnostic validity/accumulation may change.

2. **P2 — Chosen values hide invalid status and sampled semantics.** `predictive_critic.cpp:328,368-371` replaces invalid sampled speeds with zero and prints them without chosen `valid`, `dt_finite`, or tensor-shape status. Counts disclose only total invalid batches; reader cannot tell whether chosen zero means a measured sampled stop or invalid diagnostic input. Brief explicitly requires finite/shape status and explicit diagnostic invalid. Print chosen validity plus dt/tensor/finite flags; label record `sampled_chosen` (or equivalent), so selected minimum-cost sampled batch cannot be confused with MPPI weighted/executed command. Label fail flag whole-batch. Existing command audit remains source of executed speed.

3. **P2 — Required diagnostic aggregation check absent.** Existing package checks pass but do not execute new diagnostic aggregation/window logic. Add one small runnable check covering CV-bad/held-good, both bad, nonfinite native/speed/pose/gap input, startup vx1 below .30 despite later acceleration, first-second window clamp, and signed reverse. Prefer executing production diagnostic logic; a copied reimplementation can diverge and miss finding 1. Keep patch bounded and avoid new controller/configuration behavior.

## Requirements already met

- Existing score addition, max/sum accumulation order, side terms, cruise objective, `terms[best]`, and best selection remain unchanged in reviewed diff. Diagnostic values do not feed costs, commits, fail flag, or commands. No planner/YAML/TF/costmap pass added.
- CV uses exact `age+(i+1)*model_dt`, original live parameters, and original `i+=2` sampled poses. Held body uses `p[0]+p[2]*age`, `p[1]+p[3]*age`, zero velocity/time at identical poses/yaws/steps. Forecast frozen; measurement age retained.
- Diagnostic vx reads guard positive finite dt and tensor bounds; window matches cruise indices 1 through min(steps-1,ceil(1/dt)), inclusive. Signed speed preserves reverse semantics.
- Counts separate vx1 from minimum first-second speed, aggregate after scoring, and screen finite preexisting cumulative cost <1e6. Logs correctly state cost-screened is not safe and native collision mask UNKNOWN; point minima labeled `pt_min`. Emission uses existing 1000ms throttle. Sim time/frame/horizon/measured speed/track0 velocity recorded.

## Verification evidence and limits

`gemini_batchdiag_final_build.log` reports successful package build. `gemini_batchdiag_final_checks.json` contains successful exit 0 checks with `89 tests, 0 errors, 0 failures, 0 skipped`. These validate existing package tests, not new diagnostic edge cases. No deterministic scorer fixture supplied; bit-identical scoring claim rests on arithmetic/order diff inspection, not a fresh random run. Stage A legacy opposing run and aligned-command readout belong to subsequent lead validation; this review does not authorize Stage B or speed/safety changes.

Re-review only these bounded fixes plus executable diagnostic evidence before accepting patch.
