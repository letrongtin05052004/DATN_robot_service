# Task1 Report — Dynamic Avoidance (round 3, reviewer finding I1)

## Round 3 scope
Only finding: `reuseCommit` revalidated the committed lane, then searched the OTHER side before shallower lanes on the SAME side, i.e. it would cross an oncoming person when a slightly narrower same-side lane was free.

## Files changed
- `src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp`
  - `reuseCommit`: `passingLane(-kept, preferred, blocked)` → `passingLane(kept, preferred, blocked)`.
  - Rationale: `passingLane` already iterates `{occupied, -occupied}` and searches preferred→.70 on each. Passing `kept` as `occupied` makes it try all shallower same-side distances first, and only then cross the person. One-line change; no API or behavior change elsewhere. Main critic (`predictive_critic.cpp`) unchanged.
- `src/adam_corridor_controller/test/test_predictive_gap.cpp`
  - New test `PassingCommit.PrefersShallowerSameSideBeforeCrossingPerson`:
    `reuseCommit(1., .8, 1., .8, [](double s,double d){return s>0.&&d>.76;})`
    expects `valid`, `side==1.`, `distance≈.75`.

## TDD evidence
RED (before source change) — cpp check exit 1:
```
[ RUN      ] PassingCommit.PrefersShallowerSameSideBeforeCrossingPerson
test_predictive_gap.cpp:157: Failure
  same.side Which is: -1  vs 1.
test_predictive_gap.cpp:157: Failure
  same.distance = 0.8 vs .75
[  FAILED  ] PassingCommit.PrefersShallowerSameSideBeforeCrossingPerson
[==========] 20 tests from 8 test suites ran.
[  PASSED  ] 19 tests.
[  FAILED  ] 1 test
```

GREEN (after one-line source change) — cpp check exit 0:
```
[ RUN      ] PassingCommit.PrefersShallowerSameSideBeforeCrossingPerson
[       OK ] PassingCommit.PrefersShallowerSameSideBeforeCrossingPerson (0 ms)
[==========] 20 tests from 8 test suites ran.
[  PASSED  ] 20 tests.
1/3 Test #1: test_predictive_gap ..............   Passed
2/3 Test #2: test_corridor ....................   Passed
3/3 Test #3: test_prediction_layer ............   Passed
100% tests passed, 0 tests failed out of 3
Summary: 37 tests, 0 errors, 0 failures, 0 skipped
```

## Regression coverage still passing (unchanged behavior)
- `PassingCommit.CommittedLaneFreeReusesThenBlockedPicksAlternative`: committed lane free → reused; committed side fully blocked → other side chosen; only `.70` floor free on committed side → that shallower same-side lane chosen.
- `PassingCommit.AxisFlipExpressesPhysicalSideInChosenFrame`: `dot<0` still maps committed side to the physical side before validation.
- `PassingCommit.AllLanesBlockedInvalidatesPassingPreference`: both sides blocked → invalid, no false preference.
- `PassingCommit.MatchesSameBornToleranceButNotNeighbouringPerson`, `PassingState.CommitSurvivesReplanAndTrackNoiseButExpiresAndResets`, `PassingLane.*`, `PassingAxis.*`, `PassingGate.*`, `PassingHeading.*`, `PredictiveGap.*`: all green.

## Concerns / notes
- Behavior change is strictly ordering of lane candidates: shallower same-side before opposite side. If the same-side corridor down to `.70` is entirely blocked, the opposite side is still tried, then invalid if it also fails.
- Pending reviewer item (runtime-loop coverage of `decide`) not addressed here by instruction; lead verifies via Gazebo multi-cycle encounter. No template extraction done.
- No simulation was controlled. Running simulation uses an already-loaded older library; nothing in this round touched or launched it.
- No threshold relaxation, no new dependencies, no scaffolding added.
