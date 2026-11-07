# LiDAR final speed diagnosis

**Runtime speed requirement FAIL, despite valid audit and safe completed navigation. Three distinct mechanisms: startup guidance dominates speed; a real near-pass optimizer infeasibility causes zero commands; post-pass tracking drifts away from original map reference. Increasing one cruise weight does not resolve these together.** No edits, threshold changes or tests performed by reviewer.

Inputs: live/opposing_lidar_final/opposing/{metrics.json,trajectory.csv,planned_paths.json,speed_guard_states.json,collision_monitor_states.json}, live/launch_lidar_bt_final.log, current predictive critic/helpers and scene SDF. Runnable extraction: implementation/extract_lidar_speed_geometry.py. Log contains multiple runs: opposing is epoch1793634723–4736 with body moving odom4.55→2.55. Later4884–4897 is stopped encounter, not opposing. Sim alignment below reconstructed from logged odom robot coordinates, audit map_pose and recorded map_from_odom; positional match errors .001–.009m, not an exact common timestamp claim.

## Actual failures

Opposing: coverage PASS, sync_failures=[], proactive PASS, physical padded gap minimum .303912308m, no contact, zero stationary-near duration, max speed .590000004m/s, goal/Home success. Crawl spans391.321–391.776 (10 samples,min.214746),394.552–394.754 (5,min.279963),396.168–396.521 (8,min.242315). No straight_speed violation. Only straight qualifying interval405.759–407.071,1.312s, below required3s.

Stopped: same valid coverage/proactive PASS, gap .298711678m, zero stationary-near duration, max .590004215, crawl+straight_window FAIL; longest qualifying straight2.929s. This is another strict failure, not a rounded pass. Both speed bounds and original path gate remain unchanged.

## Geometry and costs

World corridor wall faces y9.825 and12.225 from actual scene boxes (centers9.75/12.30,thickness.15). Padded rectangular half-extents .27/.26 used for footprint-to-person audit; orientation-aware southern wall gap is y−(.27|sin yaw|+.26|cos yaw|)−9.825. Robot travels west, preferred side+1 in odom forward+X corresponds southern passing lane. Selected person offset.80m yields nominal robot lane near world y10.225, leaving only~.14m wall footprint gap when parallel. This is a narrow wall/person corridor, not open-space speed selection.

| Sim sample | Speed | Person gap | Southern wall gap | Observation |
|---|---:|---:|---:|---|
|391.321|.214746|3.66135|.40812|Startup still slow after fixed1.5s grace; nav .23214, yaw2.928, nav angular .21045. Guard limit0/no risk.|
|394.653|.285299|1.35092|.19679|Already near selected southern lane; nav .28470, guard around this approach uses .45/.35 limits, neither mandates<.30.|
|396.319|.247351|.44204|.12575|Recovery from actual optimizer failure; nav .23078. Live track transverse velocity reaches~.173m/s around396.0.|
|397.985|.336018|.31190|.12193|Close pass, yaw3.122, near parallel; respects .35 guard cap.|

Startup log epoch4724.221 (~sim390.615): chosen sampled trajectory native11.45,gap0,deficit59.20,heading441.99,overshoot0,cruise53.46,total566.09. At4725.918 (~391.675): native13.56,gap0,deficit53.35,heading63.87,cruise2.98. Heading/lane pursuit dominates while physical person far away. Current fixed .80m pursuit lookahead and full-horizon heading cost impose turn objective immediately; finite .40m/s cruise objective does not guarantee observed minimum. At4730.623 (~394.704), cruise still active but only3.06 cost, gap3.61,native14.42: first-second sampled future speeds can satisfy .40 while current/next executed command remains~.28. Log shows sampled minimum-cost batch, not MPPI weighted executed output; cannot infer exact competing batch costs from these terms alone.

Near pass: epoch4732.273 (~395.713) selected sampled trajectory has **gap206772.30**, native503.25,heading318.18,overshoot217.16,cruise.03. At4732.472 live lane probe `(2.68,.66)` cost254. Then **five optimizer failures/resets4732.69–4733.10**. At sim396.016 logged nav_v=0/nav_w=0 while final_v=.336 decelerates; subsequent actual speed drops below.30. This is genuine collision/feasibility loss in sampled prediction/costmap, not insufficient cruise reward. Physical measured current gap remains positive; forward predicted gap and live costmap can still exclude future trajectories. No evidence permits dropping those constraints. Live lateral track changes plus .80 lane near wall tighten dual live/anchored probe; failed batch diagnostics do not isolate raw obstacle versus synthetic body cost254 origin. No claim wall alone caused probe occupancy.

Guard close_steer=.35 and approach_steer=.45 leave room for .30 minimum. Guard limit0 means no cap, not stop. collision_monitor_states is empty; no brake exemption explains these crawl rows. Current .40 target finite cruise stays below collision penalties by design. Weight increase cannot safely force through failed optimizer.

## Why straight_window fails

After398.9 guard has no tracks/risk; robot sustains~.579m/s for long interval. It passes speed band but fails original-map-path alignment. Current map-frame distance to initial plan: .0465m@406.011, .0741@407.980, .1629@409.999, .2405@413.987, .2797@417.975. Headings remain nearly west; initial path bend0 in these rows. This is lateral tracking drift, so strict .05m initial-path gate only holds1.312s. Do not relax gate or substitute a fresh path merely to pass.

Drift is not explained by map correction alone: physical world y grows11.071@406→11.189@410→11.266@414→11.304@418, while map y grows11.0465→11.1629→11.2405→11.2797. World/map difference changes only millimetres. Native refreshed paths start near current offset robot and curve back toward goal; latest-plan distances remain~.03–.05m while original-route error grows. Latest path bend .008@406,.090@410,.138@414,.165@418. Following refreshed start-relative plans successfully is therefore insufficient evidence of returning to original corridor reference. Need route convergence, not speed threshold tuning.

## Smallest falsifiable direction / decision

No single proven one-line algorithm fix follows from this run. Existing CV, Smac, MPPI and CM can remain. Principal inconsistency is independent anchored person lane/heading pursuit versus continually replanned native route, plus soft cruise that measures sampled future acceleration rather than executed minimum. Adding more reward terms would preserve competing references.

Minimum experiment: consolidate passing guidance onto one **geometrically feasible reference** using native planned route and footprint/body/wall checks, before optimizer scoring. Reuse committed side but validate attainable lane corridor; if no feasible .30m/s candidate exists, report infeasibility and stop safely rather than force speed. Once passing envelope is behind, release passing guidance and require convergence to original corridor route rather than accepting drifting replanned starts. Remove redundant person-anchor heading pursuit only in this isolated experiment; preserve physical predictive gap, full body, native collision costs and emergency stop. This is architectural hypothesis, not approved production fix or demonstrated speed success.

Falsification: replay same initial state/tracks/path; compare unchanged critic versus consolidated-reference candidate. Record reachable .30–.60m/s trajectories, candidate wall/person minimums, native costmap collisions, sampled first command and final output. Candidate must eliminate startup/approach crawl, avoid optimizer-failure burst, retain>=existing safety thresholds, and recover original-route .05m band for>=3s at .50–.60. If no feasible batch exists under unchanged collision model, expose geometry/perception feasibility blocker first; do not tune weights or erase constraints. Repeat moving/stopped/crossing before claiming fix.
