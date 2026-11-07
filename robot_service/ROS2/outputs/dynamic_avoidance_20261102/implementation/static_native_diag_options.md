# Native static diagnostics: installed Jazzy 1.3.13

## Finding

`publish_critics_stats` does **not** exist in this installed build. Do not add a YAML key expecting it to enable telemetry.

Evidence checked on 2026-11-03:

- `/opt/ros/jazzy/share/nav2_mppi_controller/package.xml`: version `1.3.13`; `dpkg-query -W ros-jazzy-nav2-mppi-controller`: `1.3.13-1noble.20260921.031754`.
- Installed `critic_manager.hpp`: `evalTrajectoriesScores(CriticData &) const`, protected `critics_`, `critic_names_`; no statistics publisher/configuration member.
- Installed `critic_data.hpp`: shared cumulative `xt::xtensor<float, 1> & costs` and one `bool fail_flag`; no per-trajectory collision mask or per-critic cost array.
- No `publish_critics_stats` / critic-statistics string in installed headers, `libmppi_controller.so`, or `libmppi_critics.so`.
- Disassembled installed `CriticManager::evalTrajectoriesScores` at `0x74b90`: iterate critics, check `fail_flag`, invoke virtual `score`; return when failure set. No per-critic snapshot/publish operation.

Existing native `visualize` can publish candidate geometry through `TrajectoryVisualizer::add(const models::Trajectories &, ...)`, `/trajectories` `MarkerArray`, and optimal/transformed paths. Header: `tools/trajectory_visualizer.hpp`. It exposes neither sampled velocity tensors, per-critic costs, nor collision status. It cannot answer whether a fast candidate was collision-valid and lost on objective cost.

## Existing wrapper gap

`src/adam_corridor_controller/src/predictive_critic.cpp:410` defines `CostDiagCritic : CostCritic`. It calls `CostCritic::score(data)` exactly once, then diagnoses only when `data.fail_flag` is true. `diagnoseFail` checks every eighth candidate, so it is intentionally not a full-batch collision mask.

`AdamPredictiveCritic::score` returns before its diagnostic arrays when `tracks.empty()` (also stale/future age). Moving its current dynamic diagnostics below that return is insufficient: their validity requires dynamic tracks and they explicitly label collision mask UNKNOWN. `tests/check_batch_diagnostics.py` covers those dynamic speed/gap snippets; it does not prove native collision validity.

Current configured order in `src/adam_bringup/config/nav2_iuh_centered.yaml:123`:
`ConstraintCritic`, `CostDiagCritic`, `GoalCritic`, `GoalAngleCritic`, `PathAlignCritic`, `PathFollowCritic`, `PathAngleCritic`, `PreferForwardCritic`, `AdamPredictiveCritic`.

Thus a CostDiag pre-snapshot is **cumulative preceding cost** (currently Constraint), post-snapshot is Constraint + CostCritic, and post-minus-pre is CostCritic contribution. None is final native objective; later goal/path critics can reverse rankings.

## Minimum bounded next step: CostDiag diagnostic only

Extend existing wrapper, without changing critic order, scorer parameters, score arithmetic, `fail_flag`, or dependencies:

1. At most once per simulated second (also permit first call after time rewind), copy `data.costs` before native score. Keep native `CostCritic::score(data)` exactly once and unconditional as today. Diagnostic failures must not suppress native scoring. Retain existing failure diagnostics.
2. Immediately after that native call, on selected logging calls, reconstruct collision mask for **every** batch using inherited protected `worldToMapFloat`, `inCollision`, `collision_checker_`, `trajectory_point_step_`, and map cache updated by that same native call. No second native score call, zeroing costs, alternate footprint rule, or collision-cost threshold proxy.
3. Match Jazzy scorer loop exactly: `traj_len = floor(steps / trajectory_point_step_)`; `k = j * trajectory_point_step_` for `j < traj_len`; float x/y/yaw; out-of-map center cost `255`; skip in-map zero center cost; otherwise call inherited `inCollision`; first hit marks candidate colliding. Reject malformed shapes, nonfinite coordinates, invalid dt/stride, or zero native checked points as diagnostics UNKNOWN rather than falsely valid. Reuse native `inCollision` to preserve footprint/unknown-space behavior. The loop ceiling matters when steps are not divisible by stride.
4. In the same invocation, derive `vx1 = state.vx(b,1)` and `min_vx_1s` using the existing guarded speed-window convention in Adam diagnostics (`1 <= i < 1 + min(steps-1, ceil(1/dt))`). Label this window explicitly: it excludes column 0 and clamps to short horizon. Log both `vx1 >= .30` and sustained-window `min_vx_1s >= .30` counts; do not call either measured current speed. Include measured `data.state.speed.linear.x` separately.
5. Emit one summary with local invocation sequence, time, pose stamp, frame, B/S/dt/stride, fail-before/fail-after, valid/invalid/UNKNOWN mask counts, fast-valid counts. Emit at most three records: lowest post-Cost cost among all valid candidates; lowest post-Cost cost among sustained-fast valid candidates; lowest post-Cost cost among slow valid candidates. Tie-break by smallest batch index. Each record: batch index, mask, vx1/min/mean speed, pre, post, delta, endpoint. Missing category prints NONE, not a fabricated representative.

This operates when Adam is idle because wrapper does not depend on tracks. Mask and pre/post costs belong to the same original trajectory batch and scoring call. Call mask `CostCritic collision-valid at sampled points`, not whole-horizon safety or optimizer-selected command. Costmap must remain unchanged during replay; use existing controller costmap locking context, and do not acquire nested nonrecursive locks blindly. Keep all snapshot state local to invocation, so no accidental cross-batch joining.

## Deliberate scope limit

This minimum answers whether fast native collision-valid samples exist and whether CostCritic favors slow samples. It does **not** provide all per-critic costs or final native ranking. Full per-critic decomposition requires snapshots around each native critic invocation (manager instrumentation in a rebuilt MPPI package, or explicit individual critic wrappers), beyond one CostDiag wrapper. A last diagnostic tap could expose final total but still cannot recover individual Goal/Path contributions. Do not claim full decomposition from pre/post Cost alone.

Recommended first bounded experiment: one diagnostic-only wrapper patch and one short STATIC run at unchanged settings, recording at least startup plus established slow-motion batches. Stop after evidence distinguishes “no sustained-fast collision-valid samples” from “fast valid samples exist but incur higher CostCritic cost”; only then decide whether final-total/per-critic taps are necessary. No tuning or behavior change in this step.

## Required acceptance check for later implementation

Extend one existing runnable diagnostic check (or one focused assert-based check): mixed fast-valid/slow-valid/colliding candidates; footprint-only collision; free-center skip; out-of-map with tracking-unknown true/false; stride non-divisibility; invalid speed/geometry/dt shapes; all-collide and no-fast categories; time rewind. Compare unchanged native costs and `fail_flag` before/after enabling diagnostic path, including bitwise cumulative float costs. Ensure copied masks count every candidate, not current `b += 8` subset. Run `python3 tests/check_batch_diagnostics.py` for existing dynamic diagnostics and normal package build. No test or simulation was run for this read-only capability report.
