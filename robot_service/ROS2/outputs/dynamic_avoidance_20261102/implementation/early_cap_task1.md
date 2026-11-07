# Task 1 report — deadline cap 1.0 s

## Change
`predictive_gap.hpp` `deadlineIndex`: UPPER time bound fixed at 1.0 s.

```cpp
const double upper=std::max(.30,std::min(1.,static_cast<double>(steps)*dt));
const double time=std::clamp((front-.67)/closing,.30,upper);
```

No parameter, no feature flag, no config. Closing floor `.30 m/s`, `.67 m` gap, `.30 s` lower bound unchanged. Comment added: early lane checkpoint capped at fixed 1.0 s, bounded by actual encounter; finite cost, no physical guarantee, upgrade only from runtime evidence.

Untouched: `predictive_critic.cpp` root instrumentation, weights (closing `.3`, predicted-gap critical `.10`, preferred `.5`, lane `.8`, body `.8`), physical margin, raw OLS default-off dev filter. No simulator.

## TDD
RED (new test in `test_predictive_gap.cpp`, before production edit): `EncounterDeadline.ExplicitFarAndStoppedBodiesHitTheOneSecondCap` failed `deadlineIndex(4.00,.50,-.30,.05,48)` = 47, expected 19. Existing far test failed 47 vs 19, stopped case 39 vs 19, receding body 39 vs 19. 34 predictive-gap tests, 3 failing.

GREEN after the one-line clamp change: 34/34 `test_predictive_gap`, 51/51 package-wide (13 `test_corridor`, 1 `test_prediction_layer`).

## Expected-value updates (behavior change only)
- `ChoosesClosingDeadlineNotHorizonEnd`: stopped 39→19, far 47→19.
- `ClosingFloorAndRecedingBodyAddNothing`: receding body 39→19 (same stopped branch; equality with `.00` body preserved).
- New test: far body 4 m / ego .5 / body -.3 / dt .05 / steps 48 → 19; overdue body .40 → 5.
- Unchanged: 1.27 m closing at .6 m/s → 19; overlap floor → 5; short horizon (steps 5, dt .01) still clamps to 4; `DeficitAtDeadline` still asserts k=19.
- No tests deleted.

## ponytail
`upper` ceiling is a fixed wall-clock checkpoint, not an inferred physical guarantee; the `.25`-normalized deficit cost still prices a late lane change at the capped step. Upgrade path: replace the constant only if runtime bags show the 1.0 s bound under- or over-charging the encounter.
