Four tools executed in sequence.

Evidence:
1. `write_regression`: added `PassingLaneProbe.ContainsPaddedRotatedFootprintAndHalfCell` in existing test file. Old lateral half extent was `0.28`.
2. `run_red`: build succeeded, test failed as expected.
   `Expected: (hx*c+hy*s+cell_half) <= (adam_corridor_controller::kLaneProbeHalf), actual: 0.29500000000000004 vs 0.28`
   Result: `1 FAILED TEST`, exit code `1`.
3. `apply_fix`: updated header and source. `kLaneProbeHalf = 0.40m`, 25 probe points total. Old 9 points preserved verbatim (`[-0.28, 0, 0.28]` combinations), 16 outer points added. Other behavior unchanged.
4. `run_green`: colcon test executed. All 3 test executables passed. Total tests: 90 passed, 0 failures, 0 errors, 0 skipped. Diagnostic check emitted `STAGE_A_DIAG_REGRESSION_PASS`. Exit code `0`.

Fixed geometry finite heuristic applied; not full swept footprint safety proof.