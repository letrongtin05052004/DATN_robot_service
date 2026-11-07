# Stage A brief — read-only sampled-batch diagnostics

**Authorize instrumentation only. Zero scoring/control/configuration change. Stage B remains unapproved until Stage A evidence supports a specific hypothesis.** Implementer owns only `src/adam_corridor_controller/src/predictive_critic.cpp` plus one small runnable aggregation check if nontrivial helper introduced; no new planner, guidance mode, YAML, tracker filter or lateral-band helper. Preserve CV, Smac, MPPI, CM, all safety radii and strict speed gates.

## Correct proposed claims first

- Probe cell254 is a lethal costmap cell at probe point, not proof robot's oriented footprint collides. Inscribed inflation normally253, not254. Thus Claude's “254 expected because .12<.26 inscribed radius” explanation is incorrect. Source/category may be wall, dynamic body or another layer; requires evidence.
- Proposed lateralBand scans already inflated costs>=253 and subtracts half-width again: this can double-count inflation, fail immediately when center itself blocked, and a single cross-section ignores oriented footprint, along-varying geometry and chosen committed side. Do not implement/use it as physical feasibility verdict.
- Installed Jazzy State has `data.state.vx(batch,index)`; this API is valid and already used in cruiseCost. No `bestState` API established. These are sampled state velocities, not executed controls. MPPI weighted sequence/constraints and downstream guard/smoothing/CM produce actual command.
- `data.costs(b)` before custom addition is cumulative preexisting critic cost, not CostCritic-only. `CriticData.fail_flag` is whole-batch state, not per-trajectory collision mask. Native cost<1e6 does **not** certify absence of collision. Do not name such batches safe.
- Zero acceptable sampled candidates proves only absence in this sampled batch and specified checks, not physical impossibility of .30m/s under map. Positive candidates do not prove final weighted trajectory safe or executed speed. Likewise forecast/no-forecast difference demonstrates model sensitivity, not automatically tracker error: actual transverse movement may be real.

## Smallest change

Extend existing per-batch diagnostic storage near `terms` with raw minima; reuse existing physical-gap loop and preserve every existing arithmetic operation/order. Write no inputs, costs, fail_flag, commit state or commands. No diagnostic values feed behavior. No new full costmap/TF passes.

For each batch, record:

1. `native_pre`: existing `native=data.costs(b)` immediately before this critic adds cost. Existing critic is last in configured list; label remains preexisting cumulative cost, not collision boolean.
2. `min_gap_cv`, track index and horizon step/time: raw minimum of existing `predictedGap` calls, same live track parameters and **exact** `age+(i+1)*model_dt` timing, same scored steps i+=2. Preserve gap before predictivePenalty; adding min accumulation must not alter existing max/sum order. Clearly label sampled-point minimum, not continuous swept clearance.
3. `min_gap_held`: diagnostic counterpart at same pose/yaw/steps, body held at current age-compensated position: `predictedGap(x,y,yaw,p[0]+p[2]*age,p[1]+p[3]*age,0,0,0,radius_)`. Thus freeze forecast only, not measurement age. Same min across all tracks. Never score or publish held obstacle.
4. `min_vx_first_second`, `vx1`, and finite/shape status: use valid `data.state.vx(b,i)` indices from1 through `min(steps-1,ceil(1/dt))`, inclusive, matching existing cruise window. Validate positive finite dt and tensor bounds before diagnostic read; invalid→explicit diagnostic invalid, never alter scoring. Minimum is signed forward speed; reverse is not cruise. Also record `data.state.speed.linear.x`, chosen sampled `vx1`, and chosen batch index.

Retain existing terms[best] and batch best selection unchanged. Compute aggregate counters after scoring using stored raw values:

- n_batches, n_valid, n_invalid; n_vx1_ge_030 and n_min1s_ge_030 separately. Startup acceleration can make min1s criterion empty even when later .30 is achievable.
- n_min1s_ge_030_gapcv_ge_critical and corresponding held-gap count.
- Optional joint counts with finite native_pre<1e6, **named cost-screened**, threshold and semantics printed explicitly. Never call these `native_collision=false` or `safe`.
- Chosen sampled native/gap/held/speed values; first custom-term decomposition. Print whole-batch fail_flag as such.

Throttle **emission** to at most1Hz, reuse existing diagnostic cadence, include simulated now, frame ID, dt, horizon, measured speed, track count/age and raw live track velocity. Do not add10Hz full-batch costmap scanning/log spam. Since no per-batch native collision flag is exposed, true collision attribution is explicitly UNKNOWN in this stage; sample-cost screen plus optimizer-failure events is useful evidence without inventing certainty.

Executed-command evidence already exists in audit: nav_v/nav_w and final_v/final_w with historical stamps. Align by printed sim time; no subscriber/control plumbing in critic. Capture exact scenario, active parameters and critic ordering. No diagnostic should relabel its sampled minimum-cost batch as executed trajectory.

## Validation / bounded readout

One aggregation check covers: CV-gap bad/held-gap good, both bad, nonfinite input, startup vx1 below.30 despite later acceleration, index window clamp and signed reverse. Compile current package. Compare critic costs bit-for-bit on identical saved input if deterministic scorer fixture available; otherwise inspect diff that only reads/accumulates diagnostics and runs same existing arithmetic, plus existing relevant critic checks. A fresh random Gazebo rerun cannot prove bit-identical scoring by comparing cost logs alone. Retain full build/test evidence; no broad repeated suites solely for log text.

Run Stage A legacy opposing once, focus startup and near-pass optimizer failure. Readout:

- CV count0/held count>0: forecast materially excludes sampled speed candidates; inspect actual measured velocity/support history next, no automatic suppression/filter authorization.
- Both counts0: current sampled set lacks candidates under raw gap checks. Separate acceleration/sampling reachability and high native costs before calling geometry infeasible. No permission to lower margins.
- Positive gap/cost-screened candidates while output crawls: inspect custom heading/deficit costs, optimizer weighted output and downstream limits. This supports further controller diagnosis, not automatic Stage B approval.
- A native collision source cannot be inferred from cumulative cost alone. If decision hinges on it, report exact missing per-batch native mask as scoped blocker before expanding instrumentation.

Stop after one report of counters and aligned commands. No Stage B source/config edits in this task. Strict .30–.60 stable speed, .50–.60 straight interval and original-route alignment remain unchanged.
