**Choose first-1s mean, weight 200. Reject immediate `deficit_0` term.**

Reason: `vx(b,0)` is likely a constant. In stock nav2 MPPI, `updateInitialStateVelocities` writes `state.vx(:,0) = speed.linear.x` for every batch. `propagateStateVelocitiesFromInitials` then fills columns `i>=1` from `cvx(:,i-1)`, accel-clamped. A constant adds the same offset to every candidate, so it has zero gradient and no effect on choice. Check your installed `optimizer.cpp`; if it matches, `deficit_0` changes nothing.

`vx(b,1)` also fails. Accel bound ±.015/step lets candidates differ by only ~.03 at step 1. At v=.25, that is a cost spread of ~1.8, not 25. The .25 vs .35 comparison is not reachable in one step.

First 1s works. 20 steps × .015 lets speed rise to ~.55, which covers the target. Near-term crawl is no longer diluted by 28 far samples that promise speed later. That is the same postponement fix the lane deadline got.

Safety:
- Cap unchanged. Mean of normalized deficit², so a stop still pays at most 200. The immediate option raises the cap to 400.
- Still far below critical gap (200k) and collision (1e6).
- Crossing veto and goal gate unchanged.
- No clamp, no mode, no hard vxmin.

Tradeoff: near-term braking now costs up to 200 instead of a diluted share. Gap penalty grows well before critical, and the 2.4s gap horizon still sees risk early. Braking for clearance still wins.

Diff (cruise block only):

```cpp
   // Finite cruise objective over the first ~1 s only. Horizon-wide mean let
   // MPPI crawl now and promise speed later (same postponement as the lane
   // deadline). Start at i=1: vx(b,0) is the measured speed, identical across
   // batches. Cap unchanged: a stop still pays 200 << 200000 critical gap.
   // ponytail: fixed 1.0 s window; make a param if the horizon or dt changes.
   double cruise_cost=0.;
   if(cruise_active){
    const size_t n=std::min<size_t>(steps,1+static_cast<size_t>(std::ceil(1./data.model_dt)));
    double deficit=0.;
    for(size_t i=1;i<n;++i)deficit+=adam_corridor_controller::cruiseDeficitSq(data.state.vx(b,i));
    cruise_cost=200.*deficit/std::max<size_t>(n-1,1);
   }
```

Check before running: log `data.state.vx(0,0)` against `data.state.vx(1,0)`. If they are equal, column 0 is measured and the `i=1` start is correct. Then rerun 21b. Acceptance stays strict: steady speed >=.3, straight >=.5, no <=5-crawl pass.

**APPROVE this change only. Do not raise other weights.**