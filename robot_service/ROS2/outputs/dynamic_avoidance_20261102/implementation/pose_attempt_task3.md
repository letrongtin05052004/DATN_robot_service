Task3 tracking smoothing

RED first: added TrackerSmoothingGate to tests/check_dynamic_scenarios.py. Baseline production (raw last centre, 1.0s fit) failed straight gait: lateral pos 0.1113 vs <0.05. Old crossing/stop gates passed.

Production per pose_filter_architect:
- scripts/dynamic_speed_guard.py Tracker now stores fitted track['x'],track['y'].
- Raw centre default each match; when regression den valid, vx/vy are raw, then fitted intercept mx-vx*mt,my-vy*mt is stored before the existing 0.5 velocity EMA.
- Fit window changed 1.0s -> 1.5s; deque(maxlen=25) unchanged (10Hz = 1.5s).
- points remain raw for association, residual sort, retention/surface match; retention append does not refit.
- New tracks initialize x/y.
- Returned tuple uses fitted x/y, so risk_limit and moving forecast consume fitted positions.
- stopped cloud, body_cloud and tracks message now publish track['x'],track['y'].
- No deadzone, weights, models, deps, body envelope/TTL/gate changes. ponytail comment documents CV Kalman upgrade if lag gate fails.

GREEN regression: all 98 pre-existing tests pass, including concave fixture, static box, body .8, TTL and stopped-presence tests.

RED approved gate (3 of 3 new tests fail, none relaxed, inputs unchanged):
1. Straight gait: pos 0.04196 <0.05 PASS; vy 0.03878 <0.06 PASS; y+vy*2.4 = 0.13502 vs <0.10 FAIL. Position and velocity errors are positively correlated by the least-squares intercept/slope, and the 2.4s forecast amplifies that.
2. Crossing: fitted position lag PASS. Published EMA vy reaches 0.283 at t=1.9 and 0.317 at t=2.0; gate requires >0.3 strictly before 2.0, so one 10Hz frame late. Raw fit slope is >0.3 by 1.9, but published/internal vy is the approved EMA.
3. Walk stop: final vy PASS; max fitted y overshoot at stop = 0.12511 vs <0.10. The 1.5s window retains moving samples after the stop and extrapolates the intercept.

Analysis experiment only, reverted: 1.2s window makes crossing PASS and stop 0.10147 (still fail), straight forecast worse at 0.18398. Reverted to required 1.5s.

Concerns for lead:
- The 1.5s CV fit + EMA cannot meet all three approved numeric gates with the approved input fixture. Crossing is one frame late; stop overshoot 0.125; straight forecast 0.135.
- Do not relax gates or alter input amplitudes. Lead decision needed: accept measured CV limits, approve a window/model change (1.2s alone still fails two), or approve revised gate thresholds.
- No simulation commands run; source/tests only.
