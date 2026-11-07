# CostDiagCritic Fix & Validation Report

## Scope & Changes

1. **Free Center Skip Fix (`src/adam_corridor_controller/src/predictive_critic.cpp`)**
- Line 446: change condition to unconditional `if (in_map && center_cost == 0) continue;`.
- Eliminates diagnostic divergence when `possible_collision_cost_ < 1.0f`.
- Preserves single delegated call `CostCritic::score(data)` first. Adam scoring logic byte-identical.

2. **First-Hit Timing Histogram (`src/adam_corridor_controller/src/predictive_critic.cpp`)**
- Track collision count per original step `k` over 1-in-8 subset (`step_hits[k]`).
- Emit compact bounded line `COSTDIAG TIME_HIST hits=%zu bins=[k:count,...]`.
- Retain representative geometry (T0 + max 3 candidate rasters, 32x32 cap, 1 Hz detail throttle).

3. **Canonical Checker (`outputs/dynamic_avoidance_20261102/implementation/check_costdiag.py`)**
- Preflight: verifies `ros-jazzy-nav2-mppi-controller` dpkg version (`1.3.13-1noble.20260921.031754`) and SHA-256 digests for 4 native headers (`critic_manager.hpp`, `critic_data.hpp`, `optimizer.hpp`, `critics/cost_critic.hpp`). Raises `AssertionError` on discrepancy.
- Live inspection (`--live`): validates ROS 2 parameters against baseline YAML (`batchdiag_active_controller.yaml`), verifies CostDiagCritic at index 1, CostCritic absent, exact critic list order, and 10 approved parameter values.
- Plugin load verification: requires initialization marker in log.
- Optimizer failure correlation: parses `Optimizer fail to compute path` / `Optimizer failed to find a valid trajectory`, matches each warning to prior fail header within 1.0s window. Clean run returns `NO_FAILURE_EVENTS`.
- Diagnostic geometry validation: robust JSON nested polygon parser, checks `span <= 32`, exact hex length (`span_x * span_y * 2`), category checks (OOM, lethal 254, unknown 255, footprint other), future time `(k+1)*dt`.
- Negative fixtures: self-check executes 8 synthetic failure cases (uncovered failure warning, missing included detail, hex length mismatch, span > 32, category swap, dt mismatch, wrong dpkg version, header hash mismatch).

## Validation Evidence

Execution of `run_check`:
```
[SELF-CHECK] 1/6: Verifying unconditional free center skip semantics...
[SELF-CHECK] 2/6: Verifying static YAML and XML plugin...
[SELF-CHECK] 3/6: Verifying positive synthetic log fixture (2 events 0.11s apart)...
[SELF-CHECK] 4/6: Verifying NO_FAILURE_EVENTS log handling...
[SELF-CHECK] 5/6: Executing negative test fixtures (must all be caught)...
[SELF-CHECK] 6/6: Verifying installed package dpkg version and header hashes...
[SELF-CHECK] PASS: All preflight, positive fixtures, and negative checks verified.
Starting >>> adam_corridor_controller
...
100% tests passed, 0 tests failed out of 3
Total Test time (real) = 1.31 sec
Finished <<< adam_corridor_controller [1.38s]
Summary: 1 package finished [1.70s]
Summary: 89 tests, 0 errors, 0 failures, 0 skipped
```

All 5 reviewer findings addressed. No native fork, no config/scoring changes outside diagnostic block. Ready for root sim restart.
