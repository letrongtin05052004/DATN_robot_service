# Task 3 scoped corrective config

## Changes
- `tests/check_scaffold.py`: replaced VelocityDeadbandCritic-required assertions with constraints:
  - `VelocityDeadbandCritic` absent from `critics` and its config block deleted (no disabled scaffold).
  - RotationShim `angular_dist_threshold == 0.5`, `angular_disengage_threshold == 0.15`, `rotate_to_heading_once is True`.
  - `0.15 < 0.5 < abs(pi - atan2(0.246, -0.25)) ~= 0.777`.
  - Kept existing speed, horizon, clearance, collision/footprint safety checks.
- `src/adam_bringup/config/nav2_iuh_centered.yaml`:
  - Removed `VelocityDeadbandCritic` from `FollowPath.critics`.
  - Deleted `VelocityDeadbandCritic` parameter block.
  - `angular_dist_threshold: 1.0 -> 0.50`; `angular_disengage_threshold: 0.35 -> 0.15`.
  - `rotate_to_heading_once: true` unchanged.
  - No other parameters touched.

## RED
Command: run_check tuning
```
AssertionError: VelocityDeadbandCritic must stay out of critics list (goal fighting), got [... 'VelocityDeadbandCritic', ...]
```
Failure proven before YAML edit.

## GREEN
Command: run_check tuning
```
PASS: ROS2 scaffold checks succeeded.
```
Command: run_check python
```
Ran 80 tests ... OK
Ran 10 tests ... OK
Ran 31 tests ... OK
```

## Concerns
- Native `VelocityDeadbandCritic` trial removed, not accepted: it failed crossing and was not the speed root cause.
- First path angular error 0.777 > threshold 0.5, so robot rotates before MPPI handoff; prior 1.0 skipped rotation and MPPI stalled in wrong direction.
- No controller code or other tuning changed. Other workspace edits untouched.
