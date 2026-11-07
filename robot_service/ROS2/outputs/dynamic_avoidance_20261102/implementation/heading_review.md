**Verdict: PASS (code review only, heading repair scope). Runtime acceptance not verified, so this is not an acceptance PASS.**

## Critical
None.

## Important

**1. Tests cover the helper, not the runtime per-sample loop.**
- `test_predictive_gap.cpp:27-39` checks only the `passingHeadingPenalty` blend math.
- The runtime path in `predictive_critic.cpp:164-171` is untested. That path covers per-step lateral against the moving predicted body, `i+=2` sampling, `/hn` averaging, and use of `preferred_distances[pi]` as the lane.
- So the claim "average across the horizon discourages a dive-then-straighten trajectory" has no evidence beyond math.
- No helper extraction requested. Smallest fix: add a ROS-free test in the same file. Build two synthetic trajectories with arrays in a loop, using the same formula as `:166-169`:
  - (a) Smooth: lateral ramps 0 to .80, yaw goes to 0 before .70.
  - (b) Dive: yaw .6 until lateral .80, then snaps to 0.
  - Assert `avg(a) < avg(b)`, and that the first samples (lateral < lane-.30) contribute 0.
- This duplicates the formula, but it proves the averaging semantics. Real proof still needs a runtime log check of `mid=(...;yaw..)` in `:177`.

**2. Heading term stays active after the robot passes the body, inside the horizon.**
- `predictive_critic.cpp:165-170` has no per-sample `front` gate.
- The gate at `:152` uses the current pose only. Once the body is behind in later samples, lateral to the predicted body is still ≥ lane, so the penalty keeps the robot parallel and delays rejoining the path.
- This is a finite cost and does not hurt safety. Speed and steady-line behavior may still be fine, but watch the rejoin in runtime.
- Smallest fix, if it shows up in runtime: skip a sample when `cr*(x-px_t)+sr*(y-py_t) < -radius_`.

## Semantics check: does the term allow the initial maneuver and encourage early parallel?

- **Initial lateral maneuver is not blocked.** Blend is 0 while `lateral < lane-.30`, which is .40 to .50 for lanes .70 to .80. A sample turning out from the axis pays nothing until then. Correct.
- **Early parallel is encouraged.** Full weight starts at `lane-.10`. Any sample still yawed when it reaches the lane is penalized at every step, not just the endpoint. This removes the old endpoint-only loophole. Correct.
- **Dilution by averaging.** `/hn` divides by all samples, including those with blend = 0. Effective pressure is weaker than the old endpoint term when most of the horizon is still diving. `heading_weight_=12` may need tuning, but only after runtime data. No change now.
- **Axis direction is correct.**
  - Moving body: `corridorAxis` takes the opposite of the person's velocity, which is the robot's forward direction.
  - Stopped body: forward path tangent.
  - `1-cos` penalizes reversing (π gives 2). The test at `:144-153` confirms this.
- **Time indexing is consistent.** `t=(i+1)*dt` matches the gap loop at `:139`. The endpoint uses `steps*dt` at index `steps-1`, so it is consistent too.
- **Lane source is correct.** It uses `preferred_distances[pi]`, which is the revalidated lane (possibly the .70 to .75 shallow lane). The blend tracks the actual selected lane, not the .80 constant.

## Regressions
- Collision and side costs (`:139-161`) are unchanged.
- `passingCorridor` gate and frozen axis are unchanged.
- The old test at `:21-24` still holds with default `lane=.75`: .3 gives 0, .6 gives .75 blend, .8 gives 1.
- Physical collision and CostCritic are not touched (`:178`). Safety is not loosened.

## Floating-point note
`:31-33` uses `lane-.30` and `lane-.10` with `EXPECT_DOUBLE_EQ` and `NEAR 1e-12`. This passes now, but boundaries like `.70-.30` and `.80-.10` sit right at the clamp edge. It may flake if a constant changes. Optional: use `NEAR 1e-9`.

## Next step
1. Add the trajectory-average test (Important 1).
2. Run runtime with the `:177` log and check:
   - Mid-horizon yaw is close to the axis before lateral reaches the lane.
   - Steady straight speed stays at .5 to .6 m/s.
   - Rejoin time after passing (Important 2).