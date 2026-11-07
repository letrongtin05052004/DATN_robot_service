Task3 (dev-only trial): 1s OLS + k4 continuous slope-variance shrink.

RED (before edit): 3 failures
- test_straight_gait...: forecast 2.4s lateral .13502 >= .10
- test_real_crossing...: crossing vy lag >1.0s (no sample with t<2, vy>.3)
- test_walk_then_stop...: stop overshoot .12511 >= .10
Total then: 101 tests, 3 failures. Other suites: 10 OK, 31 OK.

Change (scripts/dynamic_speed_guard.py, Tracker.update only):
- history window 1.5 -> 1.0 s
- residual variance evx=sum((p[1]-mx-vx*(p[0]-t-mt))**2)/(n-2)/den; evy same
- vx*=vx*vx/(vx*vx+4.0*evx+1e-12); vy likewise
- fitted position from shrunk v, existing EMA .5 kept
- ponytail comment: development-only 1s CV OLS + slope-uncertainty shrink; ceiling: slow lateral motion biased, release blocked pending runtime + slow-walker repair.

Test strengthened: crossing onset now asserts 1<=t<2 with vy>.3 AND no t<1 sample with vy>.3 (startup false-pass guard).

GREEN: python -> 101 OK, 10 OK, 31 OK. tuning -> 101 OK. No other changes.

Exact gates (seed0 / assertions):
- 2.4s forecast lateral: .0706 (< .10) PASS
- crossing onset first sample: 1.7 s (1 <= t < 2) PASS
- stop overshoot: .0765 (< .10) PASS

Unresolved: slow lateral walker remains biased (slope shrink under-estimates slow crossers); code path still development-only, NOT release-pass. No Git, no sim commands. Files touched: scripts/dynamic_speed_guard.py, tests/check_dynamic_scenarios.py only.
