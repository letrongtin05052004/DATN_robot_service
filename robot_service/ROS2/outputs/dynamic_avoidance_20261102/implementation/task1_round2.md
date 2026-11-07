# Task1 ROUND2 report

## Changes
- `predictive_gap.hpp`
  - `passingCorridor(..., person_radius=.30, bool committed=false)`: committed skips speed branch, uses stopped ahead/offset gate on frozen axis.
  - `commitMatches` born tolerance `.75` -> `.01`.
- `predictive_critic.cpp`
  - `preferred_committed` recorded per track; `true` only when a stored commit matched and survived `prepare`.
  - Final side gate passes `preferred_committed[pi]`.
  - New commits gated by `passingCorridor(..., cr,sr,yaw0,radius_)` on free chosen axis: crossing/non-oncoming bodies keep `predictedGap` cost but acquire no passing preference.
  - Commit only stored if `commits_.size()<24`; `valid=true` set only after successful push. Capacity full => `valid=false`, no uncommitted preference.
- Physical collision scoring, observed bodies, YAML untouched.

## Tests added (RED first)
- `PassingGate.CommittedSubjectStaysValidAcrossSpeedThresholdAndTurn`: vy .14/.16/.10, yaw 0/.82/1.40/-2.92, committed true ahead true / behind false; uncommitted moving oncoming false.
- `PassingCommit.MatchesSameBornToleranceButNotNeighbouringPerson`: born diff .1 false, same born with position noise true.

## RED
```
source /opt/ros/jazzy/setup.bash; source install/setup.bash; colcon build --packages-select adam_corridor_controller
```
Compile failure proving missing signature/tolerance:
```
test_predictive_gap.cpp:94:31: error: too many arguments to function
 ‘bool adam_corridor_controller::passingCorridor(double, ... ,double)’
```
exit code 2.

## GREEN
```
source /opt/ros/jazzy/setup.bash; source install/setup.bash; colcon test --packages-select adam_corridor_controller --event-handlers console_direct+; colcon test-result --verbose
```
```
19 tests from 8 test suites ... [ PASSED ] 19 tests.  (test_predictive_gap)
13 tests ... [ PASSED ] 13 tests.  (test_corridor)
1 test ... [ PASSED ] 1 test.  (test_prediction_layer)
100% tests passed, 0 tests failed out of 3
Summary: 36 tests, 0 errors, 0 failures, 0 skipped
```
(round1 baseline 34 -> 36 with 2 new tests.)

## Concerns
- Runtime `chooseLane` loop still has no C++ integration test; root runs real Gazebo multi-cycle encounter to verify frozen axis + commit revalidation. Not waived.
- New-commit gate now also requires oncoming/stopped classification before storing; previously any free axis lane could store. Intentional per review (2)/(3).
- `reuseCommit` `dot` branch remains dead at runtime (critic always passes `1.`). Left untouched to keep diff minimal.
