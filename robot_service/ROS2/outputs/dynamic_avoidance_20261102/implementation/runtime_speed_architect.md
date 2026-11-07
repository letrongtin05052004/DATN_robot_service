**Diagnosis**

- **Lane geometry.** Axis is (-1,0), side +1, lane .75. Lane centre is y = 11.025 - .75 = **10.275**. Parallel footprint edge sits at 10.015, which leaves **.19** to the lower wall (9.825).
- **Overshoot.** Trace settles at y ≈ 10.16, so lateral = .865, an overshoot of .115. Footprint edge lands at ≈9.90, a wall gap of **.07**. This matches your report.
- **Why heading pull comes late.** `passingHeadingPenalty` blend = clamp((lat - .45)/.30). It reaches full strength only at lat = .75, which is exactly the lane. So nothing aligns the robot before it arrives.
- **Why the dive scores well.** Heading is scored only at `steps-1`. A sample can dive (yaw -2.85, deviation .29 rad) and still be parallel at the 2.4 s endpoint, so it gets zero heading cost. At v = .3 that dive drifts .3·sin(.29) ≈ **.086 m/s** toward the wall. CostCritic inflation then brakes the robot (v .098 to .08), and the turn-back makes the optimizer fail.
- **Side cost is not the cause.** It is one-sided, max(0, d - lat)², so overshoot is unpenalized but not rewarded. The person-gap term (`preferred` .50, gap .31) adds only ≈20·.144·1.25 ≈ 3.6 of push. The wall is the binding constraint, not the person.

**Fix: heading term relative to the selected lane, scored along the horizon.** No param change. Collision and stack are untouched.

`predictive_gap.hpp`:
```cpp
inline double passingHeadingPenalty(double yaw,double axis_yaw,double lateral,double lane=.75){
 // Full alignment .10 before the lane, so the robot is parallel on arrival, not after a dive.
 const double blend=std::clamp((lateral-(lane-.30))/.20,0.,1.);
 return blend*(1.-std::cos(yaw-axis_yaw));
}
```

`predictive_critic.cpp`: replace lines 162-163.
```cpp
    // Score heading along the horizon: endpoint-only lets samples dive into the wall and straighten late.
    double h=0.;size_t hn=0;
    for(size_t i=0;i<steps;i+=2){
     const double t=(i+1)*data.model_dt;
     const double hx=data.trajectories.x(b,i)-(px+p[2]*t),hy=data.trajectories.y(b,i)-(py+p[3]*t);
     h+=adam_corridor_controller::passingHeadingPenalty(data.trajectories.yaws(b,i),std::atan2(sr,cr),
       side*(-sr*hx+cr*hy),preferred_distances[pi]);++hn;
    }
    side_cost+=heading_weight_*h/std::max<size_t>(hn,1);
```

Effect: a dive at deviation .29 with lat ≥ .65 now costs about 12·.042 = .5 at every sampled step instead of 0. MPPI therefore prefers the sample that is parallel near y ≈ 10.27.

Test, added to `test_predictive_gap.cpp`:
```cpp
TEST(PassingHeading,FullAlignmentBeforeSelectedLane){
 EXPECT_DOUBLE_EQ(passingHeadingPenalty(.3,0.,.44,.75),0.);
 EXPECT_NEAR(passingHeadingPenalty(.3,0.,.65,.75),1.-std::cos(.3),1e-12);
 EXPECT_NEAR(passingHeadingPenalty(.3,0.,.55,.80),.5*(1.-std::cos(.3)),1e-12);
}
```
Existing tests still pass with the default lane=.75. Checked: .3 gives 0, .6 gives .75 < .8 gives 1.

**Acceptance (same scenario, 5 runs)**
1. Opposing goal and Home both SUCCEEDED, zero contacts.
2. Min person gap ≥ .30.
3. Min wall gap at footprint ≥ .15, and robot y ≥ 10.22 throughout the encounter.
4. Encounter speed ≥ .30 m/s. Guard cap is .30, so the target equals the cap and any dip fails. Measure from cap release.
5. Optimizer-fail warnings reduced from the baseline count, and no new collision flags.

**Rejected**
- `preferred` .60: wall is binding, so this pushes the robot further toward it.
- Raising `heading_weight` first: endpoint-only scoring is structural, and a bigger weight would still reward dives.
- An overshoot side penalty: it would pull the robot toward the person at 35·.115² ≈ .46. Add it only if the trace still shows lat > .80 after this fix.

**Missing evidence**
No per-sample log of the best trajectory's mid-horizon yaw and lateral. Log `yaws(best,steps/2)` and lateral there to confirm the dive. If the robot is parallel mid-horizon and still slow, the cause is CostCritic inflation and not this critic. In that case, check footprint inflation against the .19 lane-edge budget before touching anything else.