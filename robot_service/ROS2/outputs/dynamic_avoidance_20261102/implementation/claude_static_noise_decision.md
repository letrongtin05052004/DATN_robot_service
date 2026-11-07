**Decision: APPROVE** `regenerate_noises: false → true`, diagnostic only. Native Jazzy MPPI param, no rebuild, no vendoring, no algorithm change.

**Why plausible:** with `false`, noise set stays fixed across iterations. Warm trajectory collapse plus `n_tailfast=0` over 2.4s horizon fits stale noise never exploring a fast tail. Fresh noise each cycle tests that directly. One bool, cheap revert.

**Run protocol (paired, exact baseline):**
1. Diff only one line in controller YAML. Commit hash both runs. `ros2 param get /controller_server FollowPath.regenerate_noises` before run to confirm live value.
2. Same map, start pose, goals, bag replay or sim seed, launch, CPU load as v2 baseline.
3. Record native outputs only, no new tooling: controller_server log, `/cmd_vel`, Nav2 action result, existing cost diag.
4. Check controller loop rate. Noise regen runs in its own thread but adds CPU. If `Control loop missed its desired rate` appears more than baseline, mark FAIL. Do not drop frequency to compensate.

**Keep only if ALL pass:**
- No startup stall or crawl. 15s progress abort gone.
- Both goals SUCCESS.
- Coverage and clearance ≥ baseline. Same costmap and inflation, no clearance regression.
- No new native failure: no `No valid trajectory`, no collision, no progress-checker abort, no rate misses beyond baseline.

**Else:** exact revert to `false`. No seed, std, weight, `batch_size`, or horizon sweep.

**Caveat:** one paired run shows feasibility, not robustness. Startup stall was intermittent, so do 3 paired runs if budget allows. Same config, no tuning. Any single FAIL means revert.

**Alternative inside existing custom cpp, no shared framework:** `adam_corridor_controller` cannot reach MPPI's internal optimizer or noise state, because the binary is immutable. Only legit lever is the plugin's own output. Rejected options:
- Startup velocity floor or kick: bypasses MPPI collision scoring. Safety regression. **Reject.**
- Relax progress checker `movement_time_allowance`: hides the stall, does not fix it. **Reject.**
- Re-send plan or reset on detected stall, which forces optimizer reset via native `setPlan` path: legit and native, ~10 lines in plugin if plugin owns dispatch. **Hold as fallback only** if `regenerate_noises` fails AND logs show collapse persists from cycle 0. Bound it to reset once per goal, logged.

**Out of scope, confirmed:** native rebuild, `optimizer.cpp` tap, `cvx(:,0)` immediate classification (invalid due to accel limit), `.5` target logic.

Static fix first, as user authorized. This change touches MPPI config only, not static path. Run static v2 fix as-is with this single delta.