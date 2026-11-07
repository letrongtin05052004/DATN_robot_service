# Task 1 fix report: retain endpoint deficit + horizon average

## Scope
Only `src/adam_corridor_controller/src/predictive_critic.cpp` edited. No config, robot commands, Git, or other files.

## RED
Pre-existing runtime RED remains round 12 speed FAIL; this patch does not address or mask it. No new runtime test added (per instruction). Local `cpp` check before edit was green, so the compliance regression was code/report level, not covered by existing helper tests.

## Change
Explicitly restored endpoint normalized deficit **before** the horizon loop, then kept the new stage average:

```cpp
// Endpoint deficit catches MPC postponing the lane; horizon-averaged stage
// deficit rewards committing early. Both use the same frozen lane and axis.
const double deficit=adam_corridor_controller::passingObservedDeficit(
  data.trajectories.x(b,steps-1)-px,data.trajectories.y(b,steps-1)-py,
  cr,sr,side,preferred_distances[pi]);
side_cost+=side_weight_*deficit*deficit;
double h=0.,overshoot=0.,stage=0.;size_t hn=0;
```

Horizon loop still accumulates `stage+=d*d`, then applies
`side_cost+=side_weight_*stage/std::max<size_t>(hn,1);`.
Heading and overshoot terms unchanged. Comment block shortened from duplicate 8-line paragraph to 2 lines.

## GREEN
`run_check cpp`: build passed, 46 tests passed, 0 errors, 0 failures:

- `test_predictive_gap`: 29 passed
- `test_corridor`: 13 passed
- `test_prediction_layer`: 1 passed

Runtime safety behavior unchanged beyond intended endpoint+stage side cost: gap cost runs on every track, CostCritic collision flag/velocity commands not overridden.
