Task2 repair complete.

Files changed:
- scripts/test_dynamic_navigation.py
- scripts/dynamic_scenarios.py
- tests/check_dynamic_scenarios.py

Fixes:
1. `_path_ref` now chooses nearest Euclidean projection. Added collinear multi-segment test.
2. Proactive audit is onset-relative: baseline signed lateral at first active conflict, `CHANGE>=.20` within 3 sim sec while person remains ahead/in lane, body fully behind `.27+.25+.10=.62 m`, elapsed `pass_time_s`. All rows require contact telemetry and zero contacts.
3. Speed audit: start grace 1.5 s, goal exception `<=.60 m`, all non-exempt samples require `.3-.6`, in-place turn requires `nav_v<=.03` and `abs(nav_w)>.05`, straight requires 1.5 m chord deviation `<=.05`, heading `<=.1`, no conflict within 2.5 s, `.5-.6 m/s`, 3 s continuous coverage. Per-sample phase/reasons emitted. Missing sample data fails.
4. Added `audit_events(states,guards)`: collision state persists until next collision state; guard speed limit 0 is release, never brake; brake only `0<limit<=.05` with `imminent_intersection`/`imminent_close_body`; guard risk creates conflict but does not excuse crawl.
5. Saved reference path must be first `map`-frame plan before `after_goal`; missing path fails. MPPI selection counts `FollowPath` and `MPPI_RotationShim`. Remove-after uses `proxy['elapsed']`.
6. Stop fixture moved 1.5 s at .3 m/s to x=3.65, `stop_after_s=1.5`, travel .45 m.

TDD evidence:
- RED before production: ImportError for new audit/helper contracts; then focused metric failures for baseline offset, late shift, conflict straight classification, and sample timestamps.
- GREEN: `python` checks:
  - tests/check_dynamic_scenarios.py: 58 tests OK
  - tests/check_pedestrian_dashboard.py: 10 tests OK
  - tests/check_manual_room_test.py: 31 tests OK

No simulation control, no YAML/critic edits, no Git, no unrelated files.
