# Independent bounded fix-round 1 re-review

SPEC: FAIL — one explicitly required regression scenario remains absent.
QUALITY: PASS for reviewed production diagnostic fixes; test coverage correction pending.

Scope: original review findings only. Reviewed current `predictive_critic.cpp`, actual `tests/check_batch_diagnostics.py`, `gemini_batchdiag_fix1_finish_checks.json`, and `gemini_batchdiag_fix1_finish_sync.md`. No source changes or simulation performed.

## Closed source findings

- P1 closed: every scored sampled pose x/y/yaw, forecast time, raw CV gap and raw held gap is checked for finiteness. Sticky `b_gaps_valid` participates in `b_valid`, so a nonfinite sample cannot disappear behind another finite minimum or the finite sentinel and qualify aggregate counters. Invalid batch minima print zero only alongside explicit invalid status. Existing score operations/order remain unchanged.
- P2 source logging closed: `sampled_chosen` explicitly identifies sampled batch; `valid`, `shape_ok`, and `dt_finite` disclose diagnostic validity and guards. Combined validity includes speed/native/gap finiteness. Fail flag explicitly labeled `whole_batch_fail_flag`. Existing production cost-screened/UNKNOWN semantics preserved.

## Remaining original validation finding

**P2 — Startup acceleration scenario still missing.** `tests/check_batch_diagnostics.py:188` labels a startup check but sets measured column0=0 and future vx1=.5. This verifies skipping measured column0, not the brief-required case vx1<.30 despite later acceleration. All valid aggregate fixtures also use vx1/min1s=.40. Add a case with vx1=.10, later samples=.40, assert extracted production vx evaluation keeps vx1/min1s=.10 and aggregation excludes it from .30 counters. This is a bounded test-only fix, no production change required.

Additional nonblocking wording correction: test fixture comments `native collision`/`native clear` and report phrase `native collision mask screening` overclaim what cumulative native cost proves. Use `cost-screened`/`cost-screen rejected`; per-batch collision mask remains UNKNOWN. Actual production logging is correct.

## Evidence

Executable check extracts production C++ window/evaluation/gap-validity/aggregation snippets and compiles a temporary C++ harness. It covers CV-bad/held-good, both bad, negative sampled speed, invalid dt/shape, nonfinite sampled speed/pose, partial-invalid batches, and horizon clamp. Mock gap function substitutes for geometry; source inspection verifies actual CV/held timing and exact age compensation.

`gemini_batchdiag_fix1_finish_checks.json` reports exit 0, `STAGE_A_DIAG_REGRESSION_PASS`, and `89 tests, 0 errors, 0 failures, 0 skipped`. Finish build log reports successful package build. Passing existing cases does not cover missing startup case. Report claim of raw NaN/Inf gap testing is broader than actual fixtures: trajectory NaN is tested; explicit raw Inf gap injection is not.

No additional production scoring/control/safety issue found within requested scope. Stage A scenario/command readout and any Stage B decision remain outside this bounded re-review.
