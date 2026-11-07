# Task3 runtime tuning repair — TDD report

## Scope
Config-only repair for MPPI dynamic avoidance: earlier/preemptive lateral avoidance + independent overspeed cap. No critic code, no min-speed clamp, no live sim.

## RED
Added `check_navigation_tuning(ros2_root)` to `tests/check_scaffold.py`, called from `main()` after launch check. Uses installed `yaml`. Asserts only target values, not whole config:
- `controller_server.FollowPath.vx_max` in `[0.5, 0.59]`
- `velocity_smoother.max_velocity[0]` in `[0.5, 0.59]`
- MPPI horizon `time_steps * model_dt >= 2.4` s
- `AdamPredictiveCritic.preferred_clearance >= 0.5`
- safety unchanged: `critical_clearance == 0.1`, local costmap footprint still `[0.26, 0.25] / [-0.26, -0.25]`

`run_check tuning` RED:
```
AssertionError: FollowPath.vx_max must be in [0.5, 0.59], got 0.6
```

## Production edits (exactly four)
`src/adam_bringup/config/nav2_iuh_centered.yaml`:
- `FollowPath.time_steps: 32 -> 48` (horizon 1.6 s -> 2.4 s, `model_dt: 0.05` unchanged)
- `FollowPath.vx_max: 0.6 -> 0.59`
- `velocity_smoother.max_velocity[0]: 0.6 -> 0.59` (same for yaw slot, list stays `[0.59, 0.0, 0.59]`; was already `[0.6, 0.0, 0.6]`)
- `AdamPredictiveCritic.preferred_clearance: 0.25 -> 0.5`

Preserved: `critical_clearance .1`, `passing_clearance .8`, `side_weight 35`, `cost_weight 20`, footprint, CostCritic, PathAlign/PathFollow settings.

## GREEN
```
PASS: ROS2 scaffold checks succeeded.
```

## Extra test-harness fix (needed to reach GREEN)
`check_markdown_links` misparsed C++ lambdas (`[](double s,double)`) inside fenced code blocks in `outputs/.../task1_review.md` as markdown links (`double,double`), unrelated to task3. Stripped fenced blocks before link scan:
```python
content = re.sub(r"```.*?```", "", content, flags=re.S)
```
No authored report content or other agent source reverted.

## Concerns
- Test file `tests/check_scaffold.py` is shared; if another agent owns concurrent edits, merge the two added tests independently. My change is additive.
- `.59` cap only enforced at config level; `collision_monitor` / `RotationShimController` not retuned.
- `time_steps 48` raises MPPI compute ~50%; controller-frequency margin not measured here (no live sim). If controller misses 20 Hz, next lever is `batch_size`, not safety params.
- Acceptance not claimed: re-run Gazebo for min clearance > .10, straight speed .5-.6, encounter speed >= .3, one commit, 0 contact. If encounter speed still < .3, next step from review is `preferred_clearance .60`.
