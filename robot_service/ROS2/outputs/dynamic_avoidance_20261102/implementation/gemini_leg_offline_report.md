# Offline Experiment Report: Leg Center Compensation Candidate

## Status: EXPERIMENTAL OFFLINE ONLY
- Candidate file: `outputs/dynamic_avoidance_20261102/implementation/leg_center_candidate.py`
- Test suite: `check_leg_center_candidate.py`
- Result: 17/17 tests passing (RED baseline confirmed before implementation).
- No production edits made. No simulator or robot runtime deployment.

## Implementation Details
1. `clusters(points, origin=(0.,0.), meta=None)`:
   - Preserves tuple return API `[(x, y), ...]`.
   - Populates optional `meta` dict keyed by exact raw center tuple `(x, y)`:
     - Leg pair: `(leg_a, leg_b)`
     - Single leg: `(leg_a,)`
     - Arc/proxy/other: `None`
   - Conflicting keys on duplicates set value to `None` for raw fallback.
2. `Tracker.update(t, centers, observed_points=(), origin=(0.,0.), meta=None)`:
   - Preserves association gates (0.40m match, 0.42m dedupe, 0.4s retention, 0.8s raw support).
   - Preserves plain 1s OLS EMA 0.5 formula.
   - Raw unmodified measurement `(t, x, y)` stored in `track['points']` before compensation.
   - Pair offsets `(o1, o2)` only stored on already-matched tracks (`not is_new`) when `hypot(o) <= 0.16` and coordinates finite.
   - Single leg compensation:
     - Requires valid stored pair with `0 <= t - p_t <= 0.4`.
     - Uses predicted center `px, py = track['x'] + vx*dt, track['y'] + vy*dt`.
     - Selects closest leg candidate if gap `|d2 - d1| > 0.05`.
     - Subtracts chosen offset: `cx, cy = x - chosen[0], y - chosen[1]`.
     - Ambiguous, expired, oversized, NaN, or uninitialized tracks fall back to raw measurement `x, y`.
   - Pair memory reset on track recreation (tracker rewind or gap > 1.0s).

## Test Verification Summary
- `test_api_signatures_and_types`: Verified meta kwargs and return types.
- `test_old_api_compatibility`: Verified backward compatibility without meta.
- `test_metadata_generation`: Verified leg pair / single leg metadata mapping.
- `test_fast_1_2_alternating_pair_single`: Verified 1.2 m/s walk with alternating single legs avoids lateral jump (lateral deviation < 0.03m vs raw 0.10m).
- `test_slow_0_16_not_flattened`: Verified 0.16 m/s walk retains velocity > 0.06 m/s.
- `test_walk_stop`: Verified single leg post-stop preserves body center without jump.
- `test_same_axis_crossing_gt_0_18`: Verified transverse velocity > 0.18 m/s maintained.
- `test_v_sign`: Verified velocity signs preserve direction.
- `test_birth_count`: Verified alternating single/pair does not spawn spurious tracks or alter track birth.
- `test_new_single_unchanged`: Verified first observation of single leg uses raw center.
- `test_ambiguous_raw`: Verified ambiguous candidate gap <= 0.05m falls back to raw.
- `test_expired_future_rewind`: Verified pair expiration (> 0.4s), rewind reset, and gap reset.
- `test_malformed_finite_oversized_offset_raw`: Verified NaN and offset > 0.16m rejection.
- `test_two_people_45_apart_no_birth_drop`: Verified parallel tracks at 0.45m do not merge or drop.
- `test_input_sort_metadata_alignment_and_conflict`: Verified sorting by residual aligns dict keys; conflicting keys fallback to raw.
- `test_sudden_90deg_gait_change_ambiguous_raw`: Verified sudden gait change with ambiguous candidate distances falls back to raw.
- `test_raw_observed_leg_inside_0_4_after_comp`: Verified raw leg returns remain strictly within 0.40m disk of compensated center.

## Limitations & Safety Boundary
- Offline unit experiment only.
- Raw leg containment within 0.40m disk is local containment, NOT full-body safety guarantee.
- No safety certification or claim that old sim 144.8s failure cause is proven.
- Main guard process not wired to candidate.
