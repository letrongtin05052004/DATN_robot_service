# Static stall/crawl: root-cause hypotheses, evidence, fixes

## Root-cause hypotheses (source-backed only)

**H1. Outbound stall at x7.48 (~15s, tracks=0) is a native MPPI warm-start lock.**
- Config has `regenerate_noises: false`. In Nav2 MPPI this means one noise set, fixed from init/reset, gets reused every cycle.
- If the warm-start control sequence sits in a near-zero-vx basin, the same perturbations get re-scored every cycle. They are deterministic and cannot escape.
- `SimpleProgressChecker` fails at 15s, which triggers controller reset. Reset regenerates noise and zeros the sequence, then the robot resumes.
- The stall length equals `movement_time_allowance: 15.0`, and resume follows the reset. That pattern fits this hypothesis.
- Adam is idle and adds 0, so this is not the false-body path.
- Proof still needed: see E1.

**H2. Return crawl/stall near the box is a false body.**
- Chain from source:
  1. Box facet centroid jitters under robot rotation.
  2. 1s OLS + EMA gives `|v|≈.16`, which is >.15.
  3. `was_moving` latches permanently (one cycle is enough).
  4. The track is published to the critic, which has no min-speed filter, only age ≥.45.
  5. `predictivePenalty` (10000+)·20 yields the ~256k "giant gap critical".
- The same track also drives two more effects:
  - Guard `risk_limit` caps speed: `.12<speed` lets it through, giving `close_steer` .35 or `imminent_close_body` .001.
  - `PredictionLayer` marks the global costmap.
- Counterexample still needed before classifying: see E2. Do not touch the corner filters.

**H3. Planner "Start occupied" at (1.8,11.58) comes from that same latched track in the global `dynamic_prediction` layer.**
- The waits end exactly when the track vanishes.
- `PredictionLayer` source is not shown, so its marked cost and footprint at the start cell are unproven. Needs capture: see E3.

**H4. Interior crawl at v≈.09–.11, w≈.28–.36 is native curving avoidance, not RotationShim.**
- The shim outputs v=0 with w=±0.4. The observed samples have v>0 and w≠0.4, so the shim is excluded for these samples.
- Two candidates remain:
  - **(a)** CostCritic repulsion from `inflation_radius 2.5` / `cost_scaling 3.0`.
  - **(b)** `collision_monitor` `FootprintApproach` (`time_before_collision 1.2`) scaling downstream of the smoother.
- The review measured `cmd_vel_nav` at ~.11, so the slowdown is already present at MPPI output. (b) is therefore secondary, but it is still unmeasured.
- Rate 0.4 and threshold 0.5 do not explain these samples. Leave them alone.
- Cost asymmetry: no source evidence. No change.

## Minimal evidence (one bounded capture each, dedicated sim)

**E1 (proves or refutes H1)**
- Record `/cmd_vel_nav`, `/cmd_vel_smoothed`, `/cmd_vel`, `/collision_monitor_state`, `/speed_limit`, `/plan`, and the controller log.
- Add idle-path diagnostics. The current critic returns before its diagnostics when `tracks.empty()`, so the stall is invisible.
- **A/B test:** change only `regenerate_noises: true`, same seed and scenario.
- **H1 confirmed if** baseline stalls ≥10s with v≈0 and B does not stall, over ≥3 repeats each.

**E2 (H2)**
- For each published track: born, OLS v, net displacement of `points[0]→points[-1]`, cluster point count, `was_moving` latch time.
- Sim box pose is used for grading only, never in the product.
- **H2 confirmed if** the box track shows OLS ≥.15 with net displacement <.10 m.
- **Same capture must also show:** human tracks keep net ≥.25 m before latching. That is the counterexample check.

**E3 (H3)**
- At the "Start occupied" stamp, dump global costmap cells under the footprint, split into `obstacle_layer` vs `dynamic_