**Verdict: APPROVE narrow change**, conditional on live parameter readback after restart. Not acceptance of persistent-person, cancel/preemption, runtime-default, or dynamic-speed behavior. Those remain pending.

## Diff (centered launch only)

```python
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(pkg,'launch','mapping_navigation.launch.py')),
            launch_arguments={'params_file':RewrittenYaml(source_file=LaunchConfiguration('params_file'),
                param_rewrites={'bt_navigator.ros__parameters.default_nav_to_pose_bt_xml':
                    os.path.join(pkg,'config','nav_to_pose_stall_watchdog.xml')},
                convert_types=True)}.items()),
```

Imports already present. `pkg` comes from `get_package_share_directory`, so no workspace path is hardcoded. Dotted key is required: a leaf-only key is silently dropped because the parameter is absent from the YAML. `navigation.launch.py` and direct `mapping_navigation` callers stay on the stock tree; this scoping is intentional.

## Review agrees on

- Static evidence holds: COMPLETED both directions, clearance 15.58/13.21 cm, Home error 2.07 cm. Recovery from 205 took 5 Waits plus replan, with lethal body occupancy still present, so no semantic suppression was involved.
- Retry math is correct: 60 is per-goal and does not reset on RUNNING. 15 s is total Wait time only, not a deadline.
- No nesting, no new XML, no changes to CV/MPPI/Smac/CM/radii/sensing.

## Material risks

1. **Behavior change for empty-BT callers on centered stack.** They lose stock Nav2 recoveries (ClearCostmap, Spin, BackUp) and the stock `GoalUpdated`/`RemovePassedGoals` structure. Any FollowPath or ComputePath failure, not just 205, now retries up to 60×. This is intended, but it is a policy change. Release notes needed.
2. **No goal deadline in BT.** A persistent blocker ends only after 60 recoveries plus planning and progress-checker time, which could be tens of seconds or more. Direct clients have no 20 s watchdog. Their action timeout or cancel is the only real bound. Must be verified in persistent-person test.
3. **Preemption.** The new goal is picked up via `{goal}` at 2 Hz replan, but the retry budget carries over because preemption does not halt. Cancel and replace remain untested.
4. **Safety while waiting.** Wait does not command zero velocity. The stop relies on FollowPath being halted by RecoveryNode. Confirm `/cmd_vel` stays at zero during the Wait cycles in the persistent-person run.
5. **Unverified selection.** No live proof yet that bt_navigator loaded this XML. Required after restart:

   ```
   ros2 param get /bt_navigator default_nav_to_pose_bt_xml
   ```

   Expected value is the installed share path. If it is not, approval is void.
6. **Single-run evidence.** Five Waits sufficed once. Ghost-clear timing depends on TTL and scan, so margin is unknown.

Skipped: `navigation.launch.py` and direct `mapping_navigation` override. Add when entry-point consistency is required.