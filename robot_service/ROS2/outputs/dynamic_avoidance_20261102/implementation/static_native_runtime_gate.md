# Static native diagnostic capture — preregistered

Diagnostic-only; cannot certify repair/acceptance. Domain80, partition adam_static_native_20261103, visible Gazebo/RViz, original static box. Source YAMLtrue and unchanged LiDAR guard. Same normal Nav2 goals to(-5,11.025,pi) andHome(8,10.5,pi); no direct cmd_vel or teleport. Collector exact boundaries and measured turn restart1.5, audit default otherwise unchanged. Archive actual controller params before goals and installed library hash/mapping. Native summary collision-valid means sampled-point CostCritic only; postCost cumulative is not final native score or chosen command.

Capture complete raw topics scan/odom/tf/tf_static/map/plan/clock/body/tracks/guardstate/costmaps/commands/speedlimit, logcontrol and native diagnostics. Fullmask allB1Hz only. Need startup/current-v<.3 and nearbox crawl samples; horizon max/last1s and crossing metrics distinguish acceleration from impossible firststep.

Stop/abort on contact, existing safety limit infringement, nonfinite output, native controller failure, controller deadline regression attributable to diagnostic, or action180walltimeout. No tuning or extension of grace to recover acceptance. Record coverage/errors even onabort. Remove only owned box, cancel owned goal, flush owned bag; preserve raw failure artifacts. Diagnostic source may be retained only if independent review confirms unchanged score/fail behavior and bounded latency.

Final static acceptance still requires repairedbehavior + both goals/Home, staticclearance/nocontact, valid measuredcoverage, speed.3-.6 and straight.5-.6 outside stated exceptions, at least3pairedruns. This diagnosticrun is evidence only.
