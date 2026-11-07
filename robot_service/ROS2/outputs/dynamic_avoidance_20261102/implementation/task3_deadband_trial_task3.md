# Task 3 — native VelocityDeadbandCritic incentive

## Change
- `src/adam_bringup/config/nav2_iuh_centered.yaml`
  - Added `VelocityDeadbandCritic` to `FollowPath.critics` (kept all existing critics incl. `AdamPredictiveCritic` and rotation-shim/MPPI/Smac config untouched).
  - Added:
    ```yaml
    VelocityDeadbandCritic:
      enabled: true
      cost_power: 1
      cost_weight: 35.0
      deadband_velocities: [0.33, 0.0, 0.0]
    ```
- `tests/check_scaffold.py` (`check_navigation_tuning`)
  - Asserts native critic present in critics list and `enabled: true`.
  - Asserts `cost_power == 1`, `cost_weight == 35.0`, forward deadband `0.33` within `[0.3, 0.6]`.
  - Asserts finite deadband penalty `35 * 0.33 * time_steps*model_dt = 27.72` is below `CostCritic.collision_cost = 1e6`.
  - Asserts `FollowPath.vx_max == 0.59` retained.

## RED
`run_check tuning` before YAML edit:
```
AssertionError: VelocityDeadbandCritic must stay in critics list, got ['ConstraintCritic', 'CostCritic', 'GoalCritic', 'GoalAngleCritic', 'PathAlignCritic', 'PathFollowCritic', 'PathAngleCritic', 'PreferForwardCritic', 'AdamPredictiveCritic']
```

## GREEN
`run_check tuning` after YAML block:
```
PASS: ROS2 scaffold checks succeeded.
```

## Concerns / limits
- Soft incentive only, not a floor: `27.72` is far below `collision_cost 1e6`, so collision avoidance still dominates; critic does not enforce `vx >= 0.33`.
- No `vx_min` change (`-0.1` reverse remains below deadband and is discouraged, intended).
- No safety threshold changed.
- Goal-convergence risk (reported separately by lead, not accepted here): native critic has no goal-approach exception/threshold; it can add cost at low speed near goal and may cause overshoot/slow convergence. Runtime goal simulation must verify this; metric/scenario thresholds must not be relaxed to fit it.
- Did not run full Gazebo scenario in this batch; only static tuning check.
