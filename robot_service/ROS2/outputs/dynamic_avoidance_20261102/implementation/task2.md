Task2 frame audit repair — DONE

Owned files changed:
- scripts/test_dynamic_navigation.py
- scripts/dynamic_scenarios.py (unchanged)
- tests/check_dynamic_scenarios.py

RED (before production change):
`python3 tests/check_dynamic_scenarios.py` -> ImportError cannot import `path_frame_row` (audit metrics consumed world x/y against map path; sample had no map-frame pose).

Fix:
- `path_frame_row(row, map_pose)`: pure copy; rigid d=myaw-row_yaw rotates robot->proxy delta, mapproxy=maprobot+R(d)*delta; returns None on missing/nonfinite map_pose or missing/nonfinite world fields; no world fallback; all other fields/speeds preserved.
- `Audit.sample`: TF `lookup_transform('map','base_footprint', rclpy.time.Time(seconds=p['sim_s']))` after interpolation row construction; row['map_pose']=[x,y,yaw] or None on TF error. Read-only audit state; world x/y/yaw/proxy and clearance unchanged. goal_distance_m now from map robot pose and self.target map coords, None when TF missing.
- `Audit.save`: world rows/present drive physical aggregates unchanged; `frame_rows`/`frame_present` derived per row; any None conversion -> `[]` for proactive/crossing/speed (fail closed), no row dropped; speed events, thresholds, gap/staleness, removal marker, locked late-append, initial map plan reselect untouched.
- Fixtures annotate map_pose identity explicitly (2 existing save fixtures).

Tests added (5):
- rigid rotation/translation invariance of path_frame_row robot/proxy, world row not mutated
- non-pose fields/speeds unchanged
- missing/nonfinite map_pose -> None, never world fallback
- save metrics computed in map frame while clearance/samples stay world; missing map_pose -> proactive/crossing/speed FAIL data
- off-path map rows still FAIL (crawl); sample wiring source check for exact proxy-stamp TF and map goal distance

GREEN:
`python3 tests/check_dynamic_scenarios.py` -> Ran 117 tests OK
plus 10 and 32 tests (1 skipped) OK in same check command.

Skipped: runtime Gazebo TF validation (root runtime, not sim control here). Add when Task3 runtime run confirms exact-stamp TF.
