# Verdict

Patch acceptable as soft-bias. Not a hard guarantee of >=0.10 gap.

```yaml
CostCritic:
  near_collision_cost: 180
  critical_cost: 1000.0
```

Everything else unchanged. Restart `controller_server` rather than relying on dynamic param.

# Math check

Inflation cost is `252·exp(-3·(d - 0.26))`.

| threshold | center d | side gap (half-width .26) | front gap (half-length .27) | corner-leading gap |
|---|---|---|---|---|
| 225 (old near) | .298 | .038 | .028 | ~0 |
| 180 | .372 | .112 | .102 | ~0 (circumscribed .375) |
| 160 | .411 | .151 | .141 | .036 |

The 225 row matches the observed .04 gap, so the model fits the logs.

Penalty check: 1000 × 6/254 = 23.6 per fully-critical trajectory, versus about 4 nominal. That beats PathFollow 10.

# Risks

1. **Corner-leading yaw.** The critic scores center cost only. With threshold 180, center distance .372 is below circumscribed radius .375, so a rotated footprint (corner toward box) can reach about 0 gap with no critical penalty. The failure yaws 2.397 and -.212 are not pure 0/90°, so check each pose's support distance. If a corner leads, 180 will not hold .10.
2. **Quantization.** Center cost is sampled per 0.05 cell, so effective distance error is about ±.025–.035. Real minimum gap is roughly .07–.11, not guaranteed .10.
3. **Soft, not hard.** `critical_cost` only adds to the score. If every sample is critical, ranking falls back to other critics and the robot still squeezes through. Hard rejection comes only from footprint collision.
4. **Global path hugging the box.** PathFollow 10 / PathAlign 4 keep pulling toward a path that runs inside .372. Watch for oscillation or stall at the pinch. Progress checker allows 0.2 m in 15 s, which can trigger recovery.
5. **Start occupied 205** is a planner/costmap problem from the ghost track, not a controller one. This patch does not fix it.

# Dynamic risk (0.8 m lane, person r .4)

- Person laser hits are LETHAL and get inflated. Prediction layer `mark_cost: 120` is not inflated and stays below 180, so predicted cells never trigger critical. Good: no new blocking from prediction.
- Expected gap is about .13 per side. That is above .112, but the margin is about .02, inside quantization. Some samples will cross into critical. Because the penalty is uniform across the lane, it shifts the robot toward center rather than blocking it. Adam passing_clearance .8 is untouched.
- 160 would require .151 per side, impossible in a .13 lane. Every sample would be critical, the critic would go flat, and other critics would decide. Not a block, but no clearance shaping either. Rejecting 160 is correct.

# Retest (ordered)

1. Static box, repeat outbound and return 20+ runs each. Log min padded-footprint gap and yaw at the minimum.
2. If min gap is below .10 with a corner leading, the native 2-param patch cannot fix it. Next native step is a separate inflation tuned for the planner: global `cost_scaling_factor` 2.0 so the path keeps off the box and PathFollow stops fighting.
3. Dynamic lane with person: check pass rate and min gap to both the wall and the person.
4. Ghost replay (rosbag at view corner) to confirm start-occupied separately.

Skipped: footprint-distance critic (custom code). Add it when step 1 shows corner-leading gap below .10.