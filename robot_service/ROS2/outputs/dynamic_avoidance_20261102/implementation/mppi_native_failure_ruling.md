# MPPI native failure ruling

**Native CostCritic all-sampled-trajectories collision failure skips last AdamPredictiveCritic entirely. Current Stage A cannot observe failing native batches at its present position, regardless of throttle. Huge finite custom costs do not directly trigger this native failure path.** No production edits or simulation actions.

## Matching version evidence

Installed dpkg: `ros-jazzy-nav2-mppi-controller 1.3.13-1noble.20260921.031754`. Read-only upstream files saved under `implementation/mppi_1_3_13_source/`, fetched from `https://raw.githubusercontent.com/ros-navigation/navigation2/1.3.13/nav2_mppi_controller/`. package.xml version1.3.13. Four tag headers compare byte-identical to installed: critic_manager.hpp, critic_data.hpp, optimizer.hpp, critics/cost_critic.hpp. Thus version-specific source is strongly matched, not moving Jazzy branch speculation; installed binary was not rebuilt/disassembled in this review.

## Exact control path

1. `critic_manager.cpp:67–76`: for each configured critic, **if(data.fail_flag) break**, otherwise critic->score(data). Source centered YAML order is ConstraintCritic, CostCritic, Goal*, Path*, PreferForward, AdamPredictiveCritic(last).
2. `cost_critic.cpp:157–218`: all_trajectories_collide starts true; each sampled trajectory scans native costmap/footprint points. A collision sets trajectory_collide true and native collision cost, then breaks that trajectory's point loop. Any noncolliding trajectory clears all_trajectories_collide. At end **data.fail_flag=all_trajectories_collide**.
3. All11 built-in critic .cpp files inspected at matching tag. Only CostCritic and ObstaclesCritic write fail_flag; ObstaclesCritic is not in current configured list. Constraint/path/goal critics do not set it. Adam source adds costs but does not write flag.
4. `optimizer.cpp:194–219`: optimize generates trajectories, runs critic manager, updates weighted control sequence. evalControl loops while fallback(critics_data_.fail_flag). When flag true, fallback resets optimizer; after retry_attempt_limit exhaustion it throws **nav2_core::NoValidControl("Optimizer fail to compute path")**. prepare resets flag false for next control request. Note reset does not itself clear fail_flag; fallback retries can therefore short-circuit until exhausted. This is installed-tag source behavior, not a proposed fix.
5. `controller.cpp:94–115`: evalControl returns before visualize. Exception therefore also bypasses ordinary MPPI trajectory visualization on failing control call; enabling visualize alone does not capture failed batches.

Native collision classification is CostCritic's actual configured center/footprint/unknown handling; its “all collide” means all sampled trajectories in that pass, not proof no continuous safe physical trajectory exists. Raw cost254 at an arbitrary lane probe is still not equivalent to this whole native check.

## Implication for observed Stage A

Two exact optimizer-failure log events near wall1793637066.001/.111 are consistent with native all-colliding batches and configured critic chain. Positive custom Stage A gap/cost-screened counts before/after cannot contradict that: those are different surviving batches; failed batches never reach Adam. No near-failure last-critic output is expected even if logging throttle removed. Cumulative native cost<1e6 remains non-collision-certifying; native collision contribution is scaled by weight/traj_len in CostCritic, not a universal1e6 threshold.

Large custom gap/heading scores affect trajectory ranking and hence future sampled control distributions, so indirect history effects remain possible. But a finite score alone neither writes fail_flag nor invokes fallback; cannot attribute exact failure exception to large Adam penalty without native collision evidence. NaN/numerical effects are separate and not established here.

## Minimum diagnostic path without native fork

Use existing plugin extension point for a **temporary diagnostic subclass of installed `mppi::critics::CostCritic`**, placed in same second position instead of native instance. Override only score: capture read-only batch metadata/raw speeds before, call `CostCritic::score(data)` exactly once, then record native cost delta and `data.fail_flag` **inside wrapper before manager can short-circuit**. Log every flag=true event immediately with sim time and batch dimensions; throttle successful reports. No arithmetic reorder, extra score call, flag reset, collision-policy change or controller exception catch.

Native class, score and collision helper are inherited via installed headers/library; no copied/reimplemented native score loop needed. Diagnostic plugin name requires temporary matching parameter subtree with every original CostCritic value unchanged and verified at runtime, plus same critic order. This is diagnostic instrumentation option only, not authorized production change in this report. Keep original instance count one. A pure observer placed immediately after native CostCritic will also be skipped and cannot solve this.

If raw CV/held-gap counters on failed candidates are necessary, run read-only independent batch observer **before CostCritic** and pair by sim time/call sequence with wrapper failure record; preserve original Adam's scoring location. Reuse existing gap formulas/track input; do not move scoring Adam ahead of native critics to get logs. Narrowest first step is wrapper all-colliding flag + speed counts; native per-trajectory collision mask is local inside parent score and not exposed. Do not fabricate mask from cost threshold. No need to introduce reference planner or modify safety constraints.

Stage A can then report “CostCritic declared every sampled candidate colliding at this call” with actual metadata, distinguishing native failure from custom forecast-gap screen. Layer attribution (wall/raw obstacle/dynamic body) still requires aligned costmap evidence and must not be inferred from flag alone.
