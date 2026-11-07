# Homing diagnosis, read-only source audit, 2026-11-02

Scope: source under `robot_service/ROS2`; no ROS/Gazebo mutation; no implementation changes. Source line references relative to that directory.

## Proven behavior

1. **Blocked Home discards return intent.** `scripts/manual_room_test.py:318-324`: watchdog calls `stop_request(reason='auto_home_blocked')` when current target is Home. `scripts/adam_manual_core.py:110-117`: stop clears `pending_home` and cancels current action. `:135-140`: after terminal result and measurement, state becomes IDLE with no next goal. `scripts/manual_room_test.py:267` explicitly tells operator that a new command is required. Existing regression `tests/check_manual_room_test.py:59-62` enforces this behavior. It conflicts with requirement to resume Home once blocking person disappears.
2. **Removing crowd does not recover Home.** Actual panel uses `CrowdControl`, not old `PedestrianControl` (`scripts/manual_room_test.py:103-104`). Removal reconciles Gazebo scene and clears telemetry (`scripts/crowd_dashboard.py:42-53`), then emits success (`:95`). Backend only logs those events (`scripts/manual_room_test.py:334-337`); it neither retries Home nor requests sensor-confirmed costmap refresh. Command path `:223-228` also returns immediately after enqueueing pedestrian action. This applies to live stuck Home and to previously canceled Home.
3. **Repeated Home cannot recover an accepted, stuck Home action.** `scripts/adam_manual_core.py:108` immediately returns message if target already Home and no cancellation intent. Actual earlier session demonstrates this: `outputs/manual_room_tests/20261031_184535_834841/events.jsonl:97` reports remove OK; `:98-105` repeated Home commands generate only message, not new action. At `:106` user Stop finally cancels it. Home measurement `:111` reports 17 recoveries, CANCELED, distance ~6.186 m from Home. This session has no stall_timeout event, so it does not prove item 1 actually fired there.
4. **Watchdog can reset indefinitely with intermittent telemetry.** `scripts/adam_manual_core.py:77-78` drops anchor whenever trusted pose/distance is absent. `scripts/manual_room_test.py:306-314` requires <1 wall s odom/scan/clock and <0.5 sim s timestamps plus transform. Earlier session `events.jsonl:91-93` records NO_DATA and fresh anchor while robot remains stationary. Long wall wait therefore need not trigger 20 sim s watchdog. This is observed timing behavior, not evidence telemetry thresholds should be weakened.
5. **Costmap clearing occurs after successful Home, not before stuck Home recovery.** `scripts/adam_manual_core.py:36-37`, `scripts/manual_room_test.py:268-299`. Failed/canceled Home never starts refresh. After failed refresh, Home button only retries refresh and returns without navigating (`:231-234`). Current code retains this lifecycle intentionally; removal has no separate lifecycle.
6. **Guard publications require successful scan processing.** `scripts/dynamic_speed_guard.py:269-276` returns on missing map/odom or TF failure; `:333-339` drops expired scans and waits for TF. Predictions, bodies, tracks, SpeedLimit and heartbeat publish only at `:319-326`; no independent freshness publisher exists. Hence cap release cannot run while scan/TF processing is stalled.
7. **Forecast expiry marks entire plugin noncurrent.** `src/adam_corridor_controller/src/prediction_layer.cpp:58-69` sets `current_=false` after TTL / missing frame / forecast TF failure. This is distinct from clearing forecast cells. Since optional forecast plugin is in both local/global costmaps, missing guard output can leave navigation waiting for costmap freshness. Confirmation against running Nav2/controller logs needed; no runtime observation made here.

## What source does NOT support as indefinite stale forecast explanation

- Tracker loses absent clusters after 0.4 sim s; surface-only retention cannot renew beyond 0.8 s since real cluster (`scripts/dynamic_speed_guard.py:210-220`). Current source already contains explicit wall/box ghost-retention fix.
- Successful empty scan processing publishes empty forecast/body/track messages (`:297-321`). PredictionLayer touches previous bounds before dropping old positions (`prediction_layer.cpp:55,83-85`), TTL expires at 0.6 sim s (`:24,59,72`).
- Physical obstacle layer still separately raytraces scan: `src/adam_bringup/config/nav2_iuh_centered.yaml:231-242,277-288`. Historical physical cells outside visible raytraces can remain; no collected occupancy snapshots here prove they caused specific Home failure.
- Limiter releases from 0.001 m/s to unlimited in approximately 1.5-1.7 sim s of valid frames (`dynamic_speed_guard.py:156-165`). It does not latch permanently if valid empty scans keep processing.

## Hypotheses requiring runtime evidence

- Interrupted guard processing leaves old advisory speed cap retained by controller and makes prediction plugin noncurrent. Correlate `/dynamic_speed_guard/state` sim age/processed count, `/speed_limit`, `/scan`, TF timestamps and Nav2 costmap-current warnings.
- Physical obstacle ghosts or observed-body false association continue blocking planner/controller after removal. Capture local/global costmap before/after fresh empty scans; distinguish obstacle-layer cells from prediction bodies. Do not clear static layer or erase real obstacles.
- Current source versus installed/runtime code mismatch after user's edits. Need process/source/install hashes or launch paths before attributing runtime to current source.

## Recommended focused regression cases

1. Room goal blocked; automatic Home starts; person removed; Home completes, with no second simultaneous action.
2. Home blocked beyond watchdog deadline; terminal cancel + settled measurement; preserve pending return recovery; clear scene by LiDAR, then restart Home once. User Stop/Quit must revoke pending restart.
3. Remove while Home RUNNING or CANCELLING; success event must not send duplicate goal before terminal result; negative/stale cancel replies must not unlock new navigation.
4. Remove RPC failure or partial scene removal must not authorize recovery based only on UI state. Require fresh sensor/costmap evidence; ground-truth crowd metadata must not drive avoidance.
5. Repeated Home on stuck accepted Home provides defined recovery path, rather than message-only dead end.
6. Empty scans after moving/parked person expire tracks and body envelope; forecast cells clear but independent physical obstacle remains.
7. Guard prediction stream absent >TTL while valid physical scan remains: optional forecasts expire without permanently blocking costmap freshness. Stale scan itself must still preserve collision-monitor safety.
8. TF unavailable then restored: no old predicted cap/body survives indefinitely; valid frames release limiter smoothly.
9. Integration test must use real partial costmap update window and actual layered plugin order. Existing `test_prediction_layer.cpp` manually resets entire master and calls updateCosts over full grid, so it cannot expose incorrect dirty bounds/layer integration.
10. Static obstacle remains avoided after crowd removal; proactive moving-person steering; emergency brake only imminent dangerous encounter; resume after clearance; Home within tolerance; existing world and LiDAR-only data source preserved.

## Read-only executable checks run

`PYTHONDONTWRITEBYTECODE=1 python3` in-memory assertions passed: repeated accepted Home is message-only; blocked Home loses pending return after terminal result; empty scan observations expire track; valid-frame AdvisoryLimiter releases to unlimited within 1.7 sim s. No ROS node/action/service invoked; no source/test file changed.

Evidence limitation: earlier session is 2026-10-31, not reproduction of present user session. Recent recorded 2026-11-02 test session under `outputs/gazebo_lidar_20261102/navigation/sessions/20261102_115711_745811/events.jsonl:229,244-247` shows room watchdog fired then automatic Home and costmap refresh completed; no crowd removal in that session. Thus existing Home path can succeed; failure depends on blockage/guard/lifecycle conditions.
