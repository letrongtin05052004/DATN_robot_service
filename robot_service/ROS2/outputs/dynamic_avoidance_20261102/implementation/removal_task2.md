# Task2 repair report

## RED
Before production edits: `ImportError: cannot import name 'crossing_yield_metrics'` from `test_dynamic_navigation`.

## GREEN
`python` check: 111 tests, 10 tests, 31 tests — all OK.

## Minimal diff
- `scripts/test_dynamic_navigation.py`
  - Added `crossing_yield_metrics(rows,path,events=(),radius=.25)`:
    - accepts only physically present rows with finite synchronized `sim_s`/`proxy_sim_s`.
    - requires actual outside→inside→outside corridor transition using `abs(_path_ref signed) <= .26+radius+.10`.
    - `clear_sim_s` is first geometric exit after entry, never proxy `done`.
    - requires measured `speed_mps >= .30` starting within 3 sim s after clear, sustained 1 sim s with sample gap `<= .20`.
    - returns clear/resume/recovery/pass/failures plus aliases; `yield_interval` only when a real brake/collision event exists near encounter and resume exists.
  - `Audit.save` for `case == 'crossing'`:
    - computes crossing yield metrics and uses its pass as behavior pass.
    - feeds one extra `{'kind':'brake','start':..., 'end':resume}` to `speed_audit` only when crossing pass and real brake event exists.
    - otherwise keeps original events; overspeed checks unchanged.
    - non-crossing behavior pass remains strict `proactive_metrics`.
  - Added `--north-destination` choices `pho_truong_khoa_a`/`pho_truong_khoa_b`, default A; used only for crossing/opposing goals; balcony unchanged.
- `tests/check_dynamic_scenarios.py`
  - Added deterministic full-row crossing-yield tests: bounded resume PASS, delayed `>3s` resume FAIL, no-entry outside rows, retained done body without geometric exit, synchronized-row gate, no-event crawl exposure, Audit.save wiring, and north-destination CLI shape.
  - Existing crawl/speed/proactive tests left unchanged.
- `scripts/dynamic_scenarios.py` untouched.

## Known limits
- Corridor is geometric around the initial map path; it does not additionally gate person/robot proximity.
- Yield interval starts at first brake/collision event within `entry-5s .. clear+3s`.
- No simulator run performed; verification is harness-level Python only.
