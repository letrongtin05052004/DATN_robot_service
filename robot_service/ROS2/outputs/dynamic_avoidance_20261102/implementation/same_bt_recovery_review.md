# Same dashboard BT: static recovery review

**PASS for observed static outbound/Home and actual StartOccupied recovery. Minimum recommendation: reuse existing installed `nav_to_pose_stall_watchdog.xml` as NavigateToPose default. No new205 XML/tree needed on this evidence.** This supersedes the unvalidated new205-specific tree proposal in `lidar_only_recovery_plan.md`. No production files changed by reviewer.

## Observed result

`live/static_same_bt.json`: COMPLETED, avoidance_verified=true. Padded physical box footprint clearance minimum outbound15.5758285 cm at sim3439.026; return13.2115312 cm at sim3474.720. Outbound target error7.8007936 cm; Home error2.0732240 cm, yaw error−0.8437763°. Perceived global lethal maximum199: synthetic body occupancy remains represented; success does not depend on semantic suppression or smaller safety margins. This audit concerns recorded box geometry/poses; it does not certify every possible obstacle clearance.

`live/launch_final.log:1578–1605`: Home planner Start occupied at epoch1793633579.199726, controller canceled/halted, native Wait runs5 times at3579.252531,3579.592254,3579.932352,3580.271901,3580.711973. Four retries still report Start occupied at3579.573680,3579.913625,3580.252923,3580.692385. Last Wait succeeds3581.012361; controller resumes3581.052552. Goal succeeds3606.341675 (line1669). These are log epoch clock times, not simulated trajectory timestamps. Five Wait actions plus replan were sufficient in this run. The text error is Start occupied (action enum START_OCCUPIED=205); this review did not separately record numeric BT blackboard ports.

## Minimum native configuration

Installed path must come from `get_package_share_directory('adam_bringup')`, then `os.path.join(package, 'config', 'nav_to_pose_stall_watchdog.xml')`; do not hardcode workspace path in production.

- Shortest fix for tested centered stack: change its mapping_navigation include params_file to `RewrittenYaml(source_file=LaunchConfiguration('params_file'), param_rewrites={'bt_navigator.ros__parameters.default_nav_to_pose_bt_xml': os.path.join(pkg,'config','nav_to_pose_stall_watchdog.xml')}, convert_types=True)`. Existing centered launch imports suffice. This places existing installed BT on actual navigator path. Keep explicit dashboard goal BT unchanged. Direct mapping_navigation callers would need equivalent override if broader entry-point consistency is required.
- For `navigation.launch.py` entry point, add `'bt_navigator.ros__parameters.default_nav_to_pose_bt_xml': installed_bt_path` to existing RewrittenYaml param_rewrites. This covers its separate Nav2 bringup path.
- Alternative: use same dotted RewrittenYaml in mapping_navigation before its server loop. Both mechanisms native; choose smaller readable diff. Do not add rewrite only to centered_navigation's localization include: that rewritten file never reaches its mapping_navigation include.

Jazzy installed RewrittenYaml `add_params()` inserts missing keys only when full dotted path contains `ros__parameters`. A leaf-only `'default_nav_to_pose_bt_xml'` rewrite silently leaves this currently absent parameter unset. Direct executable check against actual centered YAML confirmed dotted path creates expected parameter and leaf-only creates none (exit0). Live navigator parameter must still be read after restart to prove selected launch path uses intended installed XML. This review did not measure live default parameter.

## Retry accounting / limits

Existing tree has single outer RecoveryNode60 with Wait0.25 and no backup or costmap clearing. Jazzy RecoveryNode increments count after recovery SUCCESS. Primary RUNNING does not reset count; successful ComputePath replans while FollowPath remains RUNNING therefore do not reset this outer budget. Primary whole-tree SUCCESS or halt/cancel resets state. Distinct failures throughout one goal consume shared60 budget. Wait failure ends tree immediately.

60×0.25=15 s nominal Wait duration maximum if all recoveries succeed. Scheduling, planning and intervening navigation add duration; **not a15 s total deadline**, nor guaranteed60 successful retries when Wait/action fails. Existing dashboard0.20 m/20 simulated-second stall watchdog remains client policy; empty-BT direct/static clients do not acquire that watchdog by selecting this XML. Their external action timeout must remain effective. Do not nest fresh205 recovery under unconditional60 retries: that would multiply/reset inner budget.

Existing dashboard tree retries any primary failure, not only205. Selecting it as common default intentionally applies that existing policy to empty-BT callers. If product requirement instead demands immediate failure for non205 or strict total205 deadline, additional policy change needs separate validation; static result does not establish that requirement.

## Remaining acceptance

Persistent occupied-start / stopped person must retain full LiDAR envelope, remain safely stopped, and terminate through finite retry/client timeout. Cancel/goal replacement response, active runtime default, and separate dynamic speed acceptance remain pending; static success proves none of these. No changes to CV, MPPI, Smac, CM, body radius, raw obstacle layer, TTL or sensing required by this recommendation. No reverse motion or new sensor proposed.
