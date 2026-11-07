# Task 1 fix — first-second cruise mean

## Verdict
DONE. RED then GREEN on `adam_corridor_controller` (74 tests, 0 failures).

## Change (3 owned files, no others touched)
1. `include/adam_corridor_controller/predictive_gap.hpp`: new `template<class SpeedAt> inline double cruiseCost(std::size_t steps,double dt,SpeedAt speed)`.
   - `steps<2` or non-finite/non-positive `dt` → `0.` (objective disabled).
   - window = `min(double(steps-1), ceil(1./dt))` capped **before** the cast, so a tiny dt cannot overflow `1/dt`.
   - mean of `cruiseDeficitSq(speed(i))` for `i = 1 .. 1+window-1`, times 200.
   - Column 0 skipped: `data.state.vx(b,0)` is the measured current speed, identical for every batch, so scoring it only adds a constant and never changes the argmin.
2. `src/predictive_critic.cpp`: replaced the whole-horizon loop with the single caller inside the existing `cruise_active` branch:
   `cruise_active ? cruiseCost(steps,data.model_dt,[&](size_t i){return data.state.vx(b,i);}) : 0.;`
   No new class/wrapper; `terms[b][5]` debug field and score accumulation order unchanged.
3. `test/test_predictive_gap.cpp`: 5 new `CruiseObjective` tests (57 total in file).

## Why
Full 2.4 h mean let a crawling candidate buy cheap current samples with promised acceleration at the horizon end. First-second mean charges the crawl actually being executed; a stop still caps at 200, far below the 200k critical-gap term and the 1e6 CostCritic collision term, so clearance still wins.

## Preserved
- noflip / pure-pursuit / all-changes behaviour, commit freeze, guard and thresholds untouched.
- Cruise weight 200 and `.40` target unchanged; no `vx(b,0)` constant term.
- Crossing / goal-distance / path-alignment gates unchanged.
- No dependency, YAML, config, sim changes. Non-finite `vx` still full penalty via `cruiseDeficitSq`.

## Tests
- `FirstSecondMeanSkipsMeasuredInitialColumn`: column 0 cannot buy a crawl out (`i?0:0.40` → 200) and is not scored (`i?0:-2` same as constant 0).
- `FirstSecondMeanGradesEveryIncludedSample`: full crawl 200; fast inside 1s then crawl 0; crawl inside 1s then fast 200; alternating mean 100.
- `FirstSecondWindowEndsAtSampleTwenty`: zero speed at column 20 (inside) → 10; at column 21 (outside) → 0.
- `ShortHorizonUsesAvailableSamples`: steps 5/3/2 use available columns only.
- `DegenerateHorizonOrDtDisablesObjective`: steps 0/1, dt 0/-.05/NaN/inf → 0; dt 1e-9 and 1e-300 stay 200 (no cast overflow).
- `StopCapsAt200AndReverseExceedsIt`: stop 200, reverse `.5` → `200*cruiseDeficitSq(-.5)` > 200, `-1e3` finite, NaN/inf → 200.

## RED evidence
First run (tests only): `error: 'cruiseCost' was not declared in this scope` at all 5 new tests, build exit 2.

skipped: integration test with real costmap/MPPI. Add when a rosbag encounter exists.
