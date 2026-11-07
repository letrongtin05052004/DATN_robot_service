# Authoritative CostDiagCritic task brief

**Temporary diagnostics only. Native `CostCritic::score(data)` exactly once remains sole cost/fail writer in wrapper. No guidance fix, safety change or native source fork.** This brief corrects and supersedes implementation details/causal table in `claude_native_failure_next.md`.

## Ownership and smallest diff

Implementer owns existing `src/adam_corridor_controller/src/predictive_critic.cpp` (append temporary CostDiagCritic class/export without altering Adam scoring), existing `mppi_critics.xml` (add distinct mppi::critics::CostDiagCritic to same library), and centered YAML critic alias/parameter block. Add one small outputs-only runnable checker. Others share codebase; preserve concurrent edits. No new C++ file/CMake target needed: current adam_predictive_critic link.txt already links `/opt/ros/jazzy/lib/libmppi_critics.so` and libmppi_controller; installed dependency exports both libraries. No package.xml version-pin edit. Preflight runtime dpkg version1.3.13-1noble.20260921.031754 and installed header match; record, fail diagnostic preflight on unexpected version.

Replace CostCritic name at index1 with CostDiagCritic, instance count one. Inherit initialize unchanged. Explicit alias params, matching current original effective values:

```yaml
CostDiagCritic:
  enabled: true
  consider_footprint: true
  cost_power: 1
  cost_weight: 6.0
  critical_cost: 1000.0
  near_collision_cost: 180
  collision_cost: 1000000.0
  near_goal_distance: 1.0
  inflation_layer_name: ""
  trajectory_point_step: 1
```

For reference, actual1.3.13 CostCritic initialize defaults are consider_footprint=false,power1,weight3.81,critical300,near_collision253,collision1e6,near_goal.5,inflation_layer_name empty,point_step2. Critic base enabled defaults true. Native weight normalizes by254 internally; preserve this by inherited initialize, do not normalize twice. If live original effective params differ from YAML above, STOP and report discrepancy before mutation; copy actual approved original values, never silently adopt new defaults.

## Wrapper behavior

Call parent once first, even on successful path; return immediately afterward if disabled or !data.fail_flag. Parent state remains unchanged. On each actual parent fail, emit small header with sim now, failure sequence, frame, B/S/dt, point_step, fail_flag, measured speed/current pose. Do not throttle away entire fail events: both failures .11s apart must be observable. Throttle **detailed** bounded rescan/raster to1Hz (rewind-safe) and indicate detail omitted on headers. Keep diagnostic overhead bounded so logging does not become new control-rate problem. Catch only diagnostic extraction/format exceptions after parent and report diagnostic error; never suppress exceptions from parent or alter flags/costs.

Read-only rescan1in8 batch subset using parent's protected worldToMapFloat/getIndex/inCollision and freshly set costmap metadata, matching parent's skip-free-point and floor(S/point_step) loop. Parent already establishes all sampled candidates collide; subset histogram is only distribution, not exact full-batch mask. For subset record first colliding original index `k=j*point_step`, batch index, pose/yaw, raw center cost, in-map flag, and `t_future=(k+1)*dt`. Index0 is first integrated pose at dt, **not current footprint at t0**; source optimizer.cpp:374–399 uses cumsum. OOM samples have no valid cell index.

Count separately: out-of-map; in-map center254 lethal; in-map center255 unknown; footprint-mediated collision from other center cost; subset with no hit. Do not use `cost>=254` as lethal category. Preserve parent's unknown policy and exact inCollision. Print actual footprint checker score/category when evaluated, including253/254/255 or negative/error if any; don't label unknown or errors collision provenance by numeric inequality alone.

Record current pose in separate t0 fields, actual center cost/in-map and footprint score. This is **not** trajectory first collision location. Log pose stamp/clock delta to expose receipt alignment. Native code controller.cpp:90–95 holds costmap mutex across entire evalControl/optimize, verified matching1.3.13 source; inherited post-parent rescan sees same locked master map. Do not add another map lock or TF wait in wrapper.

## Minimal geometry evidence on fail

Master map has no per-layer provenance. Center cell indices/world center are not first lethal footprint boundary cell. To distinguish geometric wall overlap from nearby body envelope without full-map scan:

- Once per detailed fail record frame, originX/Y,resolution,size and robot footprint vertices (actual getRobotFootprint()).
- For current footprint and at most3 representative first-hit candidate poses, output transformed footprint polygon plus **bounded local raster** covering oriented footprint AABB +1cell. Use master raw byte costs, window min/max indices, capped32×32 cells per pose; include clipped flag/limits. If footprint window exceeds cap, explicitly incomplete; no silent claim full witness. Reuse native checker for binary predicate; raster is evidence only, never input to control.
- These few hundred cells allow offline locating lethal cells intersecting polygon boundary. Center cost alone cannot locate that intersection. Preserve exact raw254 vs255 values.
- Pair sim time/frame with existing track/guard cloud and map/scene geometry offline. A master254 cell near a track does not prove which layer wrote it; if sources overlap, state attribution unresolved. No new layer subscriber/planner or full costmap dump in controller.

## Verification and one run

One outputs-only runnable checker: read live controller params and verify alias at same index, original alias absent, all10 keys above match approved original effective values, installed version, plugin loads. Parse diagnostic fixture with j0→dt, in-map255→unknown, out-of-map no-valid-index, subset count/hist sum and clipped raster; require every optimizer-failure time has corresponding fail header within bounded same-run temporal vicinity, allowing parent internal retries to skip subsequent critics. Do not rely solely on substring “some COSTDIAG exists”. Last-critic Stage A is expected absent on failed native passes.

Build changed package once and run relevant existing critic test target plus checker. Existing89 checks already passed before this additive wrapper; no invented full-suite requirement or straight regression for log text. Review diff: parent call count1, no writes to data.costs/data.fail_flag or command paths, no reordered original scoring. A fresh noisy run cannot establish bit-identical costs by visual log comparison; source delegation is primary zero-scoring-change evidence.

Then root runs one bounded same opposing scenario in existing simulation. Keep strict .30–.60 and .50–.60 straight/original-route gates. Report native fail headers, subset first-hit time distribution, current-footprint state and representative raster geometry. No automatic corrective action follows histogram alone; j0 is atdt and1in8 is sampled. Native all-collision means this sampled batch failed, not proof physical route impossible. Any tracker/layer/guidance fix needs separate evidence and authorization.

Temporary removal path: restore native CostCritic name/params, remove appended class/XML entry after causal decision. No new permanent config/API abstraction.
