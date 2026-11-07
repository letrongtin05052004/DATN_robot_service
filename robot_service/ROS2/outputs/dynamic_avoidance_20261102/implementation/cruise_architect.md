**Verdict:** Fix guard caps first; that change is config only. Add `VelocityDeadbandCritic` only if MPPI still picks speeds below .3 after the caps rise. Excuse acceleration in the metric only for a physics-bounded window, not a blanket time window.

## 1. Guard caps (first rung, root cause)

Dips to .2–.3 during steering come from the guard, not MPPI. A cap of exactly .30 next to a floor of .30 guarantees .2999 samples, because quantization and smoother rounding land just under the cap. Any cap equal to the floor fails the metric by construction.

```yaml
# guard caps: approach / steer / close_steer
approach_cap: 0.50     # was .5, unchanged
steer_cap: 0.45        # was .4
close_steer_cap: 0.35  # was .30
# unchanged: trigger .8, CollisionMonitor, critical .10
```

Safety cost of the extra speed, assuming decel = accel = .4 m/s²:
- Braking distance at .35 is .35²/(2·.4) = .153 m.
- Braking distance at .30 is .1125 m.
- The extra .04 m stays inside the .8 trigger minus the .10 critical margin.

This is justified only if `v·latency + v²/(2·a_dec) < .8 − .10 − footprint_margin` holds at .45 and .35 using your real decel and latency. Assert that in a test, not in prose. CollisionMonitor stays the hard stop and does not depend on these caps.

## 2. VelocityDeadbandCritic (second rung, only if still needed)

```yaml
critics: [..., "VelocityDeadbandCritic"]
VelocityDeadbandCritic:
  enabled: true
  cost_power: 1
  cost_weight: 35.0
  deadband_velocities: [0.33, 0.0, 0.0]
```

Facts from the header:
- The members are only `power_`, `weight_`, and `deadband_velocities_`.
- There is no `threshold_to_consider` and no goal skip.
- It penalizes `|cvx| < .33` on every timestep, all the way to the goal.

Consequences:
- **Safety holds.** A finite cost of roughly 35·.33·horizon cannot beat CostCritic's collision cost of about 1e6. A stop is still chosen whenever collision forces it.
- **Reverse escape.** The penalty uses `|vx|`. If `vx_min < 0`, a sample at −.33 avoids the penalty, so set `vx_min: 0.0` or check that the reverse cost dominates.
- **Goal fight.** Final deceleration below .33 is penalized and nothing skips it. That risks overshoot or orbiting near the goal. GoalCritic must outweigh it inside its threshold. Test that SUCCEEDED and the xy tolerance still hold. If they fail, drop to weight 15–20; do not add a custom gate.
- **Wrong signal.** It scores the sampled control, not measured speed. That helps steady cruise but does nothing for guard clipping, which is why step 1 comes first.

## 3. Startup vs crawl: the distinction

Kinematics: reaching .5 from v₀ at .4 m/s² takes (.5−v₀)/.4.
- From 0, that is 1.25 s, so the 1.5 s start grace is enough if the command ramps.
- From .3, that is .5 s.

Failing anyway means MPPI or the guard is not commanding a ramp. That is crawl, not acceleration.

Rules:
- **Acceleration (excused):** measured v lies on or above the accel-limited ramp from the last risk end.
- **Crawl (counts as failure):** v sits below that ramp, or the ramp has had time to finish.

Resume after a risk ends is the inverse of the approved brake exception, so including it is justified. It must be bounded by physics: window = (target − v_end)/a + latency, capped at 1.5 s, and starting only at an explicit risk-end event.

```python
# metric: excuse only physically-limited acceleration after an explicit event
def excused(t, v, t_end, v_end, a=0.4, target=0.5, lat=0.2, tol=0.03):
    # ponytail: constant-accel model; add jerk term if the smoother is jerk-limited
    window = min((target - v_end) / a + lat, 1.5)
    dt = t - t_end
    if dt < 0 or dt > window or v >= target:
        return False
    return v >= v_end + a * max(dt - lat, 0.0) - tol   # on the ramp, not crawling

assert excused(10.3, 0.33, 10.0, 0.25)       # ramping from .25: excused
assert not excused(10.8, 0.28, 10.0, 0.25)   # flat at .28 for .8 s: crawl
assert not excused(11.6, 0.45, 10.0, 0.25)   # past the window
assert not excused(9.9, 0.20, 10.0, 0.25)    # before the event: no blanket grace
```

`t_end` must come from an explicit guard or critic event (risk zone exit, commit cleared). Never infer it from the speed dip itself.

## Tests

1. **Unit:** the asserts above, plus a braking-distance assert for caps .45 and .35 against .8 − .10 using real decel and latency.
2. **Sim round 6, caps only:**
   - min clearance ≥ .30
   - zero contacts
   - SUCCEEDED
   - speed ≥ .3 outside excused windows
   - straight segments within .5–.6
3. **If round 6 still dips below .3:** add the deadband critic and rerun. Also add a goal-approach test (SUCCEEDED within xy tolerance, no orbit) and assert `vx_min ≥ 0`.

Skipped: per-zone deadband and a custom cruise critic. Add them only if the native deadband breaks goal convergence at every weight that also holds .3.