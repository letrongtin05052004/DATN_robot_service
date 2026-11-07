# Independent static measured-speed failure review

MEASURED STRICT-SPEED VERDICT: FAIL
EVIDENCE QUALITY: PASS for interior failure proof; exact-boundary overall PASS remains uncertified.

Read-only review of actual `static_speed_bag_audit.py`, `live/static_speed_bag_audit.json/.log`, original runner result/control/trajectory artifacts, and unchanged `speed_audit`. No ROS/robot control, replay rerun, tests, or product edits. This run used known original `static_same_bt_probe.py` plus independent bag capture, not unreviewed new live odom collector.

## Decisive interior samples

| Leg | Odom stamp | Measured speed | Goal distance | Receipt-stamped nav command(v,w) | Command age | Existing audit |
|---|---:|---:|---:|---|---:|---|
|Outbound|346.280|.090452252m/s|12.483819m|(.110309482,.278922379)|.004s|steady/crawl|
|Home|381.360|.080431411m/s|12.966937m|(.102471352,.358293474)|.006s|straight/crawl/straight_slow|

These stamps lie17.793s and8.004s after conservative trace starts328.487/373.356, far outside existing1.5s startup grace. Goal distances>>.6m exclude goal approach. Measured speeds>.03 independently exclude in-place-turn exemption, regardless of command association uncertainty. events=() creates no braking/conflict exemptions. Both samples are<.3m/s; each independently disproves unchanged strict-speed PASS. No new exemption for curved motion or static avoidance applied.

## Temporal/frame evidence

All saved raw rows carry frame `odom`, child `base_footprint`; per-leg stamps strictly increasing. Speed is hypot(stamped odom planar twist), not commanded velocity. Offline TF buffer1000s populated from bag `/tf`+`/tf_static`; lookup map→base_footprint at exact odom stamp, not latest. Rows retain resulting map pose/yaw/goal distance. Command history uses most recent recorded `/clock` at receipt of unstamped cmd_vel_nav; bisect selects latest receipt<=odom stamp with age<=.15. Selected examples have4ms/6ms age and no future command. This is receipt-time evidence, not a publish timestamp claim.

Observed trace coverage: outbound2238rows, head.013s/tail.010s/maxgap.030s,0extraction errors; Home2050rows, head.004s/tail.015s/maxgap.030s,0errors. These are trace-anchored intervals, **not exact goal-send/result coverage**. Settle samples may be included; that limitation prevents full PASS certification, but does not erase above moving/goal-far interior violations. First/last trace uncertainty is negligible relative interior samples' distances from startup/goal boundaries.

## Reported audit and navigation outcome

Unchanged audit reports outbound crawl FAIL (972violating samples), max.591280650m/s, straight window3.58s. Home reports crawl/straight_speed/straight_window FAIL (143violating samples), max.590027838m/s, straight window1.08s. Straight-window length is restricted to captured trace/path scope; decisive strict crawl proof does not depend on path alignment or the window summary.

Original static navigation result COMPLETED, avoidance_verified=true, physical point error6.501cm and Home error4.951cm. Goal/avoidance success and measured speed failure are separate findings. Current product does not meet requested static strict-speed gate in this captured run. No tuning/causal diagnosis follows from this review alone; fixed live exact-boundary collector remains a separate task if complete certification/repeat needed.
