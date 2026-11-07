# Task2 repair: unseen rear/pass after confirmed onset+shift

## Scope
Owned files only: `tests/check_dynamic_scenarios.py`, `scripts/test_dynamic_navigation.py`.

## RED
Added regressions:
- `test_unseen_rear_and_pass_after_confirmed_onset_and_shift_still_pass`: `confirmed_visible` true through onset+shift, false for rear/pass samples. Must pass.
- `test_invisible_onset_or_shift_still_fails`: all-invisible onset fails `conflict`; invisible shift fails `lateral_shift`.

Observed failure before repair: `test_unseen_rear_and_pass_after_confirmed_onset_and_shift_still_pass` returned `pass=False` because the confirmed-visibility gate skipped every rear/pass sample, leaving `pass_deadline`.

## Repair
`proactive_metrics` now:
- requires `proxy_present` for all samples;
- gates onset on `confirmed_visible`;
- gates lateral shift and `person_left` on `confirmed_visible`;
- detects pass completion from synchronized actor+robot poses once onset and `shift_in_lane` exist, even when visibility has lapsed.

Invisible shift, removed proxy, and wait-to-clear still fail. No other behavior changed.

## GREEN
`python` check: 75 + 10 + 31 tests OK.

Skipped: no new dependencies, no sim/config/critic edits.
