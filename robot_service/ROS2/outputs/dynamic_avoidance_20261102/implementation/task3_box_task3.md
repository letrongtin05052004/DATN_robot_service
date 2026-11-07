# Task 3: scoped static false-person classifier repair (DONE)

## Change
`scripts/dynamic_speed_guard.py` — `rectangular_corner` only.
- `range(3,len-3)` -> `range(2,len-2)`.
- Replaced `min(lu,lv)<.07` with `not (lo>=.07 or (lo>=.035 and hi>=.14))`.
- Unchanged: `len<7` gate, `abs dot cos > .3` gate, residual `.012`, 40-point cap in `clusters`.
- No tracker/body/`was_moving`/caps edits. No redundant second `if` from architect sketch.
- One concise ponytail comment names asymmetric short-face guard and need for separate short/short rule.

## Tests (`tests/check_dynamic_scenarios.py`, new `StaticBoxClassifier`)
- Noisy L seeds 0/7/8, deterministic generation: `rng.randint(3,18)` n/m, `uniform(.04,.35)`/`uniform(.04,.3)` lengths, gaussian `.003`. Asserts `rectangular_corner` True and `clusters` empty.
- True circles r `.045,.067,.1,.22,.25,.3,.4`, arcs 60/90/120/180 deg, noise `.003`, seeds 0..19. Asserts `rectangular_corner` False.
- Existing curved leg/cylinder tests retained and passing.

## RED
`run_check python`: FAIL `test_noisy_asymmetric_box_corner_is_not_a_person`, AssertionError False not true (seed 0, 30 points, l1 .05255, l2 .29102). 80 tests, 1 failure.

## GREEN
- `run_check python`: exit 0. 80/80 OK + 10/10 OK + 31/31 OK.
- `run_check tuning`: exit 0. 80/80 OK.

## Concerns / limits
- Synthetic remaining 7/28 false positives may persist (short/short corners or round-corner rendering); NOT claimed as all box types resolved. Needs runtime Gazebo retest.
- No simulation run performed (no simulation control available in this task).
- Shared workspace untouched outside owned files.
