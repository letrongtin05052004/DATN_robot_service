# Task1 — Instrument only: per-best-trajectory cost decomposition

File changed (only): `src/adam_corridor_controller/src/predictive_critic.cpp`
No helper/header/tests/config/param/velocity changes.

## Source changes

1. Before the per-batch loop, added debug tensor (comment explains it is instrumentation only):
```cpp
  // Debug decomposition only: [native preexisting, gap, deficit, heading,
  // overshoot]. Values are accumulated separately so score arithmetic order
  // and float rounding stay bit-identical.
  std::vector<std::array<double,5>> terms(batches);
```

2. Inside `for(size_t b...)`, added debug accumulators next to `side_cost`:
```cpp
   double side_cost=0.;
   double dbg_deficit=0.,dbg_heading=0.,dbg_overshoot=0.;
```

3. Deficit term: mirror accumulation after existing line (existing line untouched):
```cpp
    side_cost+=side_weight_*deficit*deficit;
    dbg_deficit+=side_weight_*deficit*deficit;
```

4. Heading/overshoot terms: existing two accumulations fed from named temporaries so debug can reuse same values; order preserved (deficit, heading, overshoot):
```cpp
    const double heading_cost=heading_weight_*h/std::max<size_t>(hn,1);
    const double overshoot_cost=side_weight_*overshoot*overshoot;
    side_cost+=heading_cost;
    side_cost+=overshoot_cost;
    dbg_heading+=heading_cost;
    dbg_overshoot+=overshoot_cost;
```

5. Native cost captured BEFORE addition, own physical gap term computed once, then added exactly as before:
```cpp
   const double gap_cost=weight_*(maximum+.25*sum/std::max<size_t>(count,1));
   const double native=data.costs(b);
   terms[b]={native,gap_cost,dbg_deficit,dbg_heading,dbg_overshoot};
   data.costs(b)+=static_cast<float>(side_cost+gap_cost);
```

6. After existing best selection, new throttled log line; existing `ADAM predict best` line kept verbatim:
```cpp
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM terms valid=%d dk=%zu lane=%.0f native=%.2f gap=%.2f def=%.2f head=%.2f over=%.2f total=%.2f",
    preferred_valid[0]?1:0,deadline[0],preferred_sides[0],terms[best][0],terms[best][1],terms[best][2],terms[best][3],terms[best][4],
    terms[best][0]+terms[best][1]+terms[best][2]+terms[best][3]+terms[best][4]);
```
`valid`/`dk`/`lane` are first-track values; `terms[best]` is winning batch. Fields map 1:1 to next-trial question: native CostCritic share vs physical `predictedGap` share vs lane deficit/heading/overshoot share, plus `total`.

## Scoring order — unchanged

- `maximum`/`sum` gap loop: untouched.
- `side_cost` accumulation order remains: deficit², then heading, then overshoot², per track, tracks in same order.
- Terms themselves computed with identical expressions; named temporaries hold the same double values, additions same count/order.
- Final `data.costs(b)` update: `side_cost + weight_*(maximum+.25*sum/count)` same value, same single float cast, same `+=`.
- `best` selection, `ADAM predict best` log, commit logic, tf/lane/deadline logic: byte-identical behavior.

## Verification

- Baseline before edit: `cpp` check GREEN, 50 tests, 0 failures.
- After edit: `cpp` check GREEN, 50 tests, 0 failures (test_predictive_gap 33, test_corridor 13, test_prediction_layer 1).
