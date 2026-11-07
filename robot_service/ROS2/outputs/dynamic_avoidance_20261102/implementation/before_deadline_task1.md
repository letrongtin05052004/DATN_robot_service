# Task1 rollback report: stage-cost trial

## Runtime RED (documented, no new tests)
Round13 stage-cost trial worse than round12 baseline:
- stationary 1.922 s
- min near 0.000379
- vs round12: zero full stops, min 0.089

Root cause/architect perception-jitter investigation pending.

## Change (single file)
`src/adam_corridor_controller/src/predictive_critic.cpp`
Removed exact stage-cost trial lines:
```cpp
double h=0.,overshoot=0.,stage=0.;size_t hn=0;
...
const double d=adam_corridor_controller::passingObservedDeficit(...);
stage+=d*d;
...
side_cost+=side_weight_*stage/std::max<size_t>(hn,1);
```
Removed `stage` from comment; endpoint description shortened to 2 lines:
```cpp
// Endpoint deficit catches MPC postponing the lane; same frozen lane/axis.
```

## Retained
- Endpoint normalized observed deficit (`const double deficit`, unchanged)
- Physical gap penalty (`predictivePenalty`)
- Heading penalty
- Overshoot penalty
- Map-cardinal axis and passing gates/commits

No other files changed.

## Verification
Baseline build/test before edit: `46 tests, 0 errors, 0 failures`.
After rollback: `46 tests, 0 errors, 0 failures` (29 + 13 + 1 + 3 ctest, 100% pass).

DONE
