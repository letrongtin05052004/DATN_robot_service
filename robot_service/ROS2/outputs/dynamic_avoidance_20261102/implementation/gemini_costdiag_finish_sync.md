CostDiagCritic implemented. Validation complete.

### Actions
1. `src/adam_corridor_controller/src/predictive_critic.cpp`:
   - Appended `CostDiagCritic` class derived from `CostCritic`.
   - Calls `CostCritic::score(data)` exactly once. No cost or fail_flag mutation.
   - Throttles detailed failure dump to 1 Hz (rewind-safe). Always emits `COSTDIAG FAIL_HEADER` on collision failure.
   - Rescans 1-in-8 trajectory batch using parent collision checker and float map lookup.
   - Logs `COSTDIAG T0_STATE`, `COSTDIAG MAP_META`, `COSTDIAG SUBSET_HIST` (categories: OOM, lethal 254, unknown 255, footprint-mediated other, no hit).
   - Generates hex raster windows (capped 32x32) for T0 footprint and representative candidate poses.
   - Exported `mppi::critics::CostDiagCritic` plugin.

2. `src/adam_corridor_controller/mppi_critics.xml`:
   - Added `CostDiagCritic` entry to `adam_predictive_critic` library.

3. `src/adam_bringup/config/nav2_iuh_centered.yaml`:
   - Replaced `CostCritic` at critics index 1 with `CostDiagCritic`.
   - Replaced parameter block with all 10 explicit identical parameters.

4. `outputs/costdiag_checker.py`:
   - Added checker script supporting `--self-check` and `--live <log>` modes.
   - Validates installed dpkg version, YAML critic presence/order/params, XML export, and diagnostic regex parsing.

### Build and Test Evidence
- Built `adam_corridor_controller` via `colcon build`.
- Ran isolated tests (`test_predictive_gap`, `test_corridor`, `test_prediction_layer`).
- Result: 89 tests ran, 0 errors, 0 failures, 0 skipped. Exit code 0.

### Next Step
Root executes target opposing scenario in simulation to capture live failure rasters.
