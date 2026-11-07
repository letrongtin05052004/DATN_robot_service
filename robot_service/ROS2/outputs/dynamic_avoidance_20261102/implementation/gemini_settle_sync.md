# Settle-Anchor Test Fixture Repair Report

## Root Cause
In `src/adam_corridor_controller/test/test_predictive_gap.cpp`:
1. Convergence target expectations used wrong sign (`-.52+.16*exp(...)` instead of `-.52-.16*exp(...)`).
2. Clamping step expectations used incorrect exponents and base anchor values (`-.52+.16*(1-exp(-.5))` instead of `-.68+.16*(1-exp(-1.))`).
3. Direction checks asserted `EXPECT_LT(anchor, -.68)` when anchor settles upward towards `-.52` (`EXPECT_GT(anchor, -.68)`).
4. Ordering test used `1.0` s timestamps exceeding the `0.6` s TTL, expiring state before testing order effects.
5. Retreat fixture test loop omitted lifecycle `prepare` calls, preventing expected advance of epoch timestamps.
6. Rewind test passed timestamp argument in the wrong position of `r.commit(...)`.

## Actions Taken
Updated `src/adam_corridor_controller/test/test_predictive_gap.cpp` strictly conforming to review specification:
- Fixed analytic decay target signs in `FreshStoppedLineSettlesToRouteReferenceWhileFar` and `SameElapsedSettlesSameAtDifferentSampling`.
- Fixed `SingleSettleStepClampsAtHalfSecond` and `SettleMovesOnlyRouteReferenceAnchor` expected clamp values to `-.68+.16*(1.-std::exp(-1.))`.
- Updated directional assertions to `EXPECT_GT(anchor, -.68)` across non-finite input, goal change, TTL, and ordering test cases.
- Repaired retreat loop to call `prepare(.05, ...)` and `prepare(t, ...)` on successive far settles.
- Repaired settle ordering test timestamps from `1.` to `.1`.
- Corrected `r.commit` argument ordering in `NonFiniteInputRewindAndInvalidStateLeaveAnchor`.

## Verification
Executed `run_check` regression suite:
- `test_predictive_gap`: 72 tests passed (0 failures).
- `test_corridor`: 13 tests passed (0 failures).
- `test_prediction_layer`: 1 test passed (0 failures).
- Total: 89 tests passed, 0 failures, 0 errors. Result: GREEN.
