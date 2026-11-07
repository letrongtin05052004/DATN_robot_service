## Verdict: PASS

No blockers found. Static review only; no runtime claim.

### Sign check

- **Moving body:** `corridorAxis` negates the body velocity, so the axis is the robot's forward direction for an oncoming body.
  - `front = cr*(px-rx)+sr*(py-ry)` is positive when the body is ahead.
  - `body = cr*vx+sr*vy` is negative for an oncoming body, so `-body` adds closing speed. Correct.
- **Stopped body:** the axis is the forward path cardinal, `body ≈ 0`, and closing speed equals the ego floor. Correct.
- **Committed body:** `cr/sr` come from `matched` before the deadline loop. The deadline uses the same frozen axis as the deficit, overshoot and gate. Consistent.
- **Ego speed:** `data.state.speed` is the base-frame twist. Rotating it by `yaw0` into the global frame, then projecting onto the axis, is correct.
  - A reversing or slow ego is floored to `.30` by `max(.30,ego)`.
  - A receding body adds nothing because of `max(0,-body)`.

### Integration check

- **Not candidate-dependent:** `deadline[]` is computed once per cycle, before the batch loop, from measured state and track data. It never uses `data.trajectories`, `cvx`, or `vx` tensors. Every candidate is graded at the same `dk`.
- **Gating matches the scoring loop:** `deadline` is only computed when `(cr,sr)!=0 && preferred_valid`. The default `steps-1` is never read for invalid tracks.
- **Index bounds:** `steps<2` returns early. `deadlineIndex` clamps to `[0,steps-1]`. `clamp(lo=.30, hi=max(.30,…))` keeps `hi>=lo`, so there is no UB.
- **Finite inputs:** track data are finite-filtered at the subscription. `dt>0` is guarded.
- **Hard prediction unchanged:** the `predictedGap`/`predictivePenalty` loop is untouched. Overshoot and heading are unchanged except that they now use the frozen lane.
- **No scaffolding:** no flag, no new parameter. Matches the authorization.

### Arithmetic check of tests

| call | time | index |
|---|---|---|
| `1.27,.30,-.30` | `.6/.6=1.0s` | `lround(20)-1=19` ✓ |
| `1.27,.30,0` | `2.0s` | `39` ✓ |
| `4.00,…` | `5.55` clamped to `2.4` | `47` ✓ |
| `.40,…` | negative, floored to `.30` | `5` ✓ |
| `dt=.01, steps=5` | upper bound `.30` | `29` clamped to `4` ✓ |
| `steps=1` | n/a | `0` ✓ |

Float residue such as `1.0000000000000002/.05` does not cross a `.5` boundary, so `lround` is stable.

### Nits (non-blocking)

1. **Test count:** the file has 33 `TEST`s. If you expect "51" colcon results, that total must include lint and other targets. Confirm the number against the real `colcon test-result --verbose` output rather than this file.
2. **RED baseline:** `EncounterDeadline.*` tests fail on baseline as a compile error (`deadlineIndex` is undefined), not as an assertion failure. That is acceptable as RED, but say so explicitly in the report.
3. **No integration test for deadline grading:** `DeficitAtDeadlineChargesCurrentLateralShortfall` composes the two helpers by hand. Nothing exercises the critic picking `dk` from the trajectory. That is acceptable for unit scope, but not evidence that the `.082` crawl is gone. Runtime must show it.
4. **Hard-coded `.67`** duplicates `preferred_`/`radius_`-derived intent. Consider a `ponytail:` comment naming it a fixed encounter gap and noting when to derive it.