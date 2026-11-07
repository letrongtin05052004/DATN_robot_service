# Offline Leg Center Candidate Review & Fix Report

## Scope & Constraints
- Candidate file: `outputs/dynamic_avoidance_20261102/implementation/leg_center_candidate.py`
- Test file: `outputs/dynamic_avoidance_20261102/implementation/check_leg_center_candidate.py`
- Scope: OFFLINE candidate fix only. No production files modified, no runtime wiring, no Gazebo simulation or ROS 2 node execution.

## Review Findings Addressed
1. **Compensated OLS history / separate raw evidence**:
   - `track['raw'] = (t, x, y)` records explicit raw cluster evidence upon association.
   - Compensation computed using previous track state and `dt = t - prev_last` BEFORE history append.
   - Single compensated center `(t, cx, cy)` appended to `track['points']` once; OLS regression operates strictly on compensated history without duplicate append or zero-dt artifacts.
   - Raw fallback leaves `cx, cy` identical to raw measurement without dropping observations.
2. **Malformed metadata fallback & guard**:
   - `clusters` `set_meta` guards against non-dict outer objects (`isinstance(meta, dict)`).
   - `Tracker.update` validates outer metadata type and coordinate tuples: requires 1-tuple or 2-tuple of 2D points, finite numbers, rejects boolean and non-numeric types before arithmetic.
   - Offsets bounded to `<= 0.16m`. Sentinel `None` preserved for conflicting clusters.
   - Track pair memory validation verifies finite numeric non-bool coordinates and timestamps, preventing corrupted pair memory injection.
3. **Behavioral Checks Extended (RED then GREEN)**:
   - Initial run of extended checks against previous raw-history candidate produced RED (10 test failures including missing `raw`, uncompensated history, elevated transverse velocity, and outer metadata crashes).
   - After candidate updates, all 17 tests PASS cleanly (GREEN).
   - Validated:
     - Alternating pair/single compensated points history and raw preservation.
     - Velocity preservation at 0.16 m/s (vx = 0.16 ± 0.02, vy <= 0.04).
     - Crossing motion transverse speed remains > 0.18 m/s with single leg compensation.
     - Outer malformed metadata (str, list, int) and coordinate malformations (bool, NaN, Inf, None, bad dimensions) fallback cleanly to raw.
     - Sorting reversal preserves distinct person offsets and IDs.
     - Future pair timestamps and expired pairs (> 0.4s) fallback to raw.
     - Raw containment disk and compensated center assertions.
   - Added ponytail comment addressing 0.05 ambiguity.

## Remaining Limits
- Candidate remains completely unwired from production pipeline; no live node deployment.
- Offline tests do not replace physical robot trials or dynamic simulation replays.
- Leg surface fitting is bounded to local 2D arc observations; compensation relies on recent pair observation within 0.4s and cannot recover whole-body envelope when tracks diverge or both legs remain occluded.
