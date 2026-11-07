Task2 metrics repair — DONE

RED (before production edits)
- `python3 tests/check_dynamic_scenarios.py`: 3 new tests failed.
  - `test_shift_inside_controller_onset_range_counts_from_its_start`: failures `['lateral_shift','shift_change','conflict_shift','pass_deadline']` — onset gate at 3.0 m started after the robot had already shifted, so baseline was .25 and no new change was counted.
  - `test_off_path_aligned_sample_is_steady_not_straight`: phase `'straight' != 'steady'` — heading-only classification labelled an off-path sample (y=.4) as straight.
  - `test_sufficient_straight_samples_after_rejoin_still_pass`: `['straight_speed']` — off-path aligned .4 samples polluted straight coverage.

Changes (scripts/test_dynamic_navigation.py, metrics only)
1. Onset gate `0<gap<3.` → `0<gap<=4.5`, matching the controller critic's passingCorridor onset (4.5 m front).
2. Shift gate `0<gap<3.5` → `0<gap<=4.5`, so a shift measured from the true 4.5 m onset baseline counts.
3. Straight classification now also requires `ref[0]<=.05**2` (reference distance ≤ .05 m) in addition to chord deviation ≤ .05 and heading error ≤ .1 rad, so lateral return-to-path after avoidance is not "straight" even when yaw is momentarily aligned.

Unchanged: 3 s shift deadline, .20 m lateral threshold, 3 s straight window, .5 m/s straight minimum, .3 m/s steady minimum, .6 m/s cap.

Regression tests added (tests/check_dynamic_scenarios.py)
- Synthetic confirmed person 4.0 m front, robot shifts .25 during 3.8 m approach then retains lateral to pass; old 3.0 m baseline failed, new gate passes with onset baseline 0 and no `shift_deadline`.
- Off-path aligned .4 m/s sample is `steady`, not `crawl`/`straight_speed`, and yields no straight coverage (`straight_window`).
- Same-offset early phase followed by sufficient on-path straight samples later still passes with ≥3 s coverage.

GREEN
- `python3 tests/check_dynamic_scenarios.py`: 78 OK
- `python3 tests/check_pedestrian_dashboard.py`: 10 OK
- `python3 tests/check_manual_room_test.py`: 31 OK

Scope: no config, controller, sim, or scenario changes; no deps; no Git.
