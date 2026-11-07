# Settle fixture re-review

**Spec PASS. Quality PASS for scoped C++ fixture repair. No remaining blocker found.** Reviewed current `test_predictive_gap.cpp` settle section (~846–988) against `settle_gpt_review.md`; no source/test edits or test rerun.

- Residual expectations now correctly use `-.52-.16*exp(-4)` and `-.52-.16*exp(-2)`. Existing .003 residual bound and 1e-6/1e-9 tolerances remain intact.
- Half-second cap and anchor-only tests correctly expect `-.68+.16*(1-exp(-1))` with original 1e-12 tolerance. Assertions preserving side, distance, birth, live body, velocity, timestamp and axis remain.
- Movement comparisons now require anchor greater than -.68, consistent with approach toward -.52. Nonfinite-input equality checks and goal/TTL clear checks remain; no safety assertion removed.
- Retreat test advances lifecycle with `prepare` after near and each far sample. Each .5 s interval stays inside .6 s TTL; residual <.01 remains meaningful.
- Ordering test uses .1 s in both branches, inside TTL: settle-before-prepare moves and preserves valid state, prepare-before-settle yields zero dt and exact unchanged anchor. This now tests real ordering instead of expiry.
- Rewind fixture now commits with `now=10.` (rather than displaced positional arguments). `prepare(10.1)` remains valid; settle at 10.05 is a true backward interval and leaves anchor exactly unchanged.

No weakened tolerance, deleted check, production algorithm change or lifecycle shortcut found in this scoped section. Direct helper-only long-gap calls deliberately isolate cap/anchor mutation; production expiry remains separate, covered by reset test.

Verification evidence: final entry of `gemini_settle_checks.json` has exit 0, CTest `100% tests passed, 0 tests failed out of 3`, and colcon result `Summary: 89 tests, 0 errors, 0 failures, 0 skipped`. Earlier failed entry is retained history, superseded by final run. These are recorded implementer results, not a new reviewer execution.

Scoped fixture repair accepted. Runtime navigation/speed/Home acceptance remains independent and pending its own evidence.
