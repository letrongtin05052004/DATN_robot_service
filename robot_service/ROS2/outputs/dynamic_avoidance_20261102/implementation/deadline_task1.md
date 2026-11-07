# Task 1 TDD report: encounter-deadline deficit

## Root cause fixed
Endpoint lane deficit was graded at `steps-1`. On a receding horizon the endpoint moves forward every cycle, so a slower robot kept "promising" the lane later: observed robot lateral stuck at .67 on a .80 lane, speed crawling at .082 even with a dev-filtered `vy~=0`. The deficit is now graded at the step where the measured body line actually reaches the .67m encounter gap.

## Files changed (owned only)
1. `src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp`
   - `#include <cstddef>`.
   - ONE pure helper, no feature flag, no new abstraction:
     ```cpp
     inline std::size_t deadlineIndex(double front,double ego,double body,double dt,std::size_t steps){
      if(steps<1||!(dt>0.))return 0;
      const double closing=std::max(.30,ego)+std::max(0.,-body);
      const double time=std::clamp((front-.67)/closing,.30,std::max(.30,static_cast<double>(steps)*dt));
      const long k=std::lround(time/dt)-1;
      return static_cast<std::size_t>(std::clamp<long>(k,0,static_cast<long>(steps)-1));
     }
     ```
     - closing = `max(.30, ego)` + `max(0., -body)`; slow/reverse ego cannot buy time (floor .30).
     - receding body (positive along speed) adds nothing.
     - time clamps to `[.30, max(.30, steps*dt)]`, so near bodies get .30s and far bodies clamp to the endpoint.
     - zero steps / non-positive dt returns 0.

2. `src/adam_corridor_controller/src/predictive_critic.cpp`
   - `if(steps<2)return;` after the trajectory shape read (deadline and endpoint indices need a real horizon).
   - Per-track deadline computed ONCE before the batch loop from measured current state, not from trajectory tensors:
     ```cpp
     const double evx=std::cos(yaw0)*data.state.speed.linear.x-std::sin(yaw0)*data.state.speed.linear.y;
     const double evy=std::sin(yaw0)*data.state.speed.linear.x+std::cos(yaw0)*data.state.speed.linear.y;
     front = cr*(px-rx)+sr*(py-ry);
     ego   = cr*evx+sr*evy;
     body  = cr*p[2]+sr*p[3];
     deadline[pi]=deadlineIndex(front,ego,body,data.model_dt,steps);
     ```
     - `px,py` are the same age-compensated observed body line, `cr,sr` the same frozen robot-forward axis. Tracks with zero axis or no passing preference keep `steps-1` (they are skipped by the side-cost gate anyway).
   - Side cost now grades the SAME `passingObservedDeficit` at `dk=deadline[pi]` instead of `steps-1`; no deficit double count. Hard physical gap penalty, heading penalty, overshoot, commit/passing gates, side weights and stage average cost unchanged.

## TDD
RED (tests first, before any production edit):
```
$ run_check cpp  ->  exit_code 2
error: 'deadlineIndex' was not declared in this scope
  test/test_predictive_gap.cpp:323 ... :356
```
Build failure at the real absent helper (no stub pre-approved), recognized RED.

GREEN after helper + critic wiring:
```
Summary: 50 tests, 0 errors, 0 failures, 0 skipped
100% tests passed, 0 tests failed out of 3
```

## New tests (`test/test_predictive_gap.cpp`, suite `EncounterDeadline`, dt=.05, 48 steps)
1. `EncounterDeadline.ChoosesClosingDeadlineNotHorizonEnd`
   - near `(1.27,.30,-.30)` => 1.0s => k=19
   - stopped body `(1.27,.30,0)` => 2.0s => k=39
   - far `(4.0,.30,-.30)` => clamps endpoint => k=47
   - already overlapping `(.40,.30,-.30)` => .30s floor => k=5
2. `EncounterDeadline.ClosingFloorAndRecedingBodyAddNothing`
   - ego .05 equals ego .30 (same .30 floor), reversing ego -.40 also equal
   - receding body +.40 equals stopped body (k=39)
3. `EncounterDeadline.DegenerateHorizonStaysInBounds`
   - steps=0, dt=0, dt=-.05 => 0
   - k in `[0, steps-1]` for steps 1,2,3,5,48 both far ahead and far behind
   - steps=1 => 0; short horizon `.01*5` clamps to 4
4. `EncounterDeadline.DeficitAtDeadlineChargesCurrentLateralShortfall`
   - k=19 asserted; .67 lateral on .80 lane => deficit .52 => 35*.52^2=9.464 (rivals PathFollow), endpoint read would have been 0.

## Verification
- `run_check cpp` final: exit 0, 50 tests, 0 failures.
- Compilation of `adam_predictive_critic` clean; no config/YAML/Python/sim edits, no Git, no other owners' files touched.

## Deliberate limits
Skipped: throttled deadline diagnostic log (optional in scope) — add when runtime traces must show `t/index/lateral` per track. Diagnosis uses fixed `.67` gap and `.30` closing floor; parameterize when corridor geometry changes.
