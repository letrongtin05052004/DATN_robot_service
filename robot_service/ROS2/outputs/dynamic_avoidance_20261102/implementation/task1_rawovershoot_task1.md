# Task3 overshoot repair — TDD report

## Scope
Files changed (only owned):
- `src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp`
- `src/adam_corridor_controller/src/predictive_critic.cpp`
- `src/adam_corridor_controller/test/test_predictive_gap.cpp`

No config, guard, sim, or parameter change. Existing endpoint one-sided side cost, heading average, and physical collision cost untouched.

## RED
Added `PassingOvershoot` tests first. `run_check cpp` failed to compile:
```
test_predictive_gap.cpp:42:19: error: 'passingOvershoot' was not declared in this scope
```
Red confirms helper missing and old behavior (no horizon overshoot term).

## GREEN
Helper in `predictive_gap.hpp`:
```cpp
inline double passingOvershoot(double lateral,double lane=.75){
 return std::max(0.,lateral-lane);
}
```
Distance, not squared. Zero inside lane and exactly at lane.

Runtime loop in `predictive_critic.cpp` (same committed axis, same selected lane, same future body position, same `i+=2` sampling as heading loop):
```cpp
    // Cap lateral overshoot past the selected lane anywhere on the horizon:
    // a sample that dives toward the wall and returns by the endpoint still pays.
    double h=0.,overshoot=0.;size_t hn=0;
    for(size_t i=0;i<steps;i+=2){
     const double t=(i+1)*data.model_dt;
     const double hx=data.trajectories.x(b,i)-(px+p[2]*t),hy=data.trajectories.y(b,i)-(py+p[3]*t);
     const double lateral_i=side*(-sr*hx+cr*hy);
     overshoot=std::max(overshoot,adam_corridor_controller::passingOvershoot(lateral_i,preferred_distances[pi]));
     h+=adam_corridor_controller::passingHeadingPenalty(data.trajectories.yaws(b,i),std::atan2(sr,cr),
       lateral_i,preferred_distances[pi]);++hn;
    }
    side_cost+=heading_weight_*h/std::max<size_t>(hn,1);
    side_cost+=side_weight_*overshoot*overshoot;
```
No target-undershoot term added; `side_cost` endpoint term unchanged.

## Tests
- `PassingOvershoot.InsideAndAtLaneZeroBeyondLaneIsDistance`: lateral .70 -> 0, .75 -> 0 exactly, lane+.115 (.865) -> .115, .80 -> .05, .90 -> .15.
- `PassingOvershoot.MaxMidHorizonOvershootSurvivesEndpointReturn`: horizon samples {.70,.865,.80,.75}; max overshoot .115 while endpoint one-sided term is 0; cost `35*.115*.115` positive and exact.

`run_check cpp` after edit: `100% tests passed, 0 tests failed out of 3`; predictive_gap 23/23. Package summary: 40 tests, 0 errors, 0 failures, 0 skipped.

## Limits
Finite penalty only: magnitude `side_weight_*.115^2 ≈ .46` at the reported trace, far below native physical cost 1e6, so wall/collision remains dominant. Runtime effect (y10.165 -> lower lateral, wall gap) NOT verified — requires robot trial. Fix not claimed; needs sim/robot acceptance run by owner of that scope.
