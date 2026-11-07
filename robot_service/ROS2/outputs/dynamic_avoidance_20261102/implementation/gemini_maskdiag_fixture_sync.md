# Stage A Batch Diagnostics Test Fixture Repair Report

## Changes Made
- Modified `tests/check_batch_diagnostics.py` in `test_native_classification_and_weight()`:
  - Updated configured weight to 6.0f, with protected weight `6.0f / 254.0f`.
  - Set `collision_cost = 1e6f`, `critical_cost = 1000.0f`, `trajectory_point_step = 1`, `steps = 48`, yielding `L = 48`.
  - Restored `pre` cost scale to `100000.0f` (`1e5`).
  - Added assertions for `C = 492.125984` and `F = 23.622047` within tolerance `1e-4`.
  - Retained power!=1, NaN, ambiguous midpoint, and 1e9 precision limit test checks.

## Validation Results
- Executed `run_check`.
- Results: exit status 0, output `STAGE_A_DIAG_REGRESSION_PASS`.
- All native classification tests passed.
