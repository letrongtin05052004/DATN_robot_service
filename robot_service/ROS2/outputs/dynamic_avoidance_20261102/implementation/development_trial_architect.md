**Decision: APPROVE Gazebo DEVELOPMENT trial. REJECT release.** Slow-walk release stays unresolved. No deadline set.

**Why approve trial**
- Unchanged gates hold: 3 seeds, 0 gates PASS. 50 seeds straight: 0 fail, 0 cross, 0 stop.
- Raw-scan CollisionMonitor and physical envelope unchanged. Monitor is independent of the forecast, so physical stop does not depend on the estimator.
- More offline estimator probes have stopped paying off. Alpha-beta at 200 seeds failed the same noise/stop tradeoff. Runtime is the only way to learn whether the root cause actually fixes user crawl.

**Why reject release (exact remaining risk, from table)**
- **Lateral 0.1 m/s** (axis 1, ±0.1): missed2s = 18. Max delay is 1.9/1.8 s. Min settled ratio is 0.307/0.353, so the forecast sees about 31–35% of true lateral speed.
- **Lateral 0.2 m/s**: ratio 0.622/0.650, and it does not reach 0.15 within 1.2 s on 30/50 seeds. Delay at −0.2 is 1.8 s vs 1.3 s at +0.2, so the response is asymmetric.
- **Longitudinal 0.1**: ratio 0.708–0.761, delay 1.3–1.4 s. Underreported, but no misses.
- **Risk gate**: settled min 0.123 vs 0.12. That is a 0.003 margin and not robust.
- **Forecast position underbias**: up to 0.077 × 2.4 = 0.185 m.
  - This exceeds the critical 0.1 m margin. The planner can treat a slow lateral walker as clear of critical while it is not.
  - It consumes 37% of the preferred 0.5 m clearance, so expect clearance violations at the planner level.
  - The only thing catching this case is the raw CollisionMonitor. Expect late hard stops instead of smooth yield at 0.1 lateral.

**Trial conditions**
1. Run in Gazebo only, with no physical robot.
2. Mark the trial with a launch/param name only, for example `dev_trial_ols_k4:=true`. Default it to off. Change no algorithm and no margin.
3. Log forecast vs ground truth, planner clearance, and CollisionMonitor stop events per run.
4. Count every 0.1 lateral case where the CollisionMonitor triggered before the planner yielded. Treat that number as the release blocker metric.
5. Make no final acceptance claim from the trial results.

**Minimal OLS repair avoiding all slow bias and noise**
None exists inside current constraints. A k=4 window over 1 s is a fixed bias/variance tradeoff. Lowering slow-speed bias raises noise, and lowering noise raises bias. Fixing both needs a different estimator, window, or margin, and all of those are excluded. Stop the probes and run the trial.

Confirm that the existing k4 path does not use the `track[-1][1:]` 4-tuple unpacking from the rejected proposal before launch.