**Pick: normalize the deficit by `/.25`.** Keep heading blend and `side_weight` as they are. Also measure the deficit against the observed body line, same as overshoot. Without that, the 16× gain also multiplies lateral-velocity forecast noise.

**Why this, not the other two:**
- **Stop/reverse comes from the same deficit.** At offset .665 the predicted gap is `.665-.26-.30 = .105`, only 5mm above `critical .10`. Any sample, pose noise or person drift crosses the 10000 cliff. MPPI brakes or reverses, and speed fails. At .80 the gap is .24, well clear of the cliff.
- **`side_weight 80` is wrong.** It also scales overshoot to 80*(x/.1)², which over-stiffens the wall side. The deficit would only reach 80*.135² = 1.46, still below PathFollow ~1.35+.
- **Delaying the heading blend is wrong.** Heading cost at .665 is `12*.825*(1-cos)`. That cost is near 0 once parallel, so heading does not hold the robot at .665. The weak deficit does.

**Numbers:**
- Deficit .135: `(.135/.25)² = .2916`, ×35 = 10.2, which beats PathFollow ~1.35.
- 0.3m startup shift: (1.2)²·35 = 50.
- Worst case, lateral 0 on a .8 lane: (3.2)²·35 = 358.
- Bounded and finite. Below CostCritic 1e6 and the predictive critical 10000*20.

Diff, `predictive_gap.hpp` (add after `passingObservedOvershoot`):
```cpp
// One-sided deficit short of the selected lane, normalized by .25m so a .135m
// shortfall (35*.54^2=10.2) beats PathFollow instead of settling short at the
// .10 critical-gap edge. Observed body line, same as overshoot: a noisy
// lateral velocity forecast must not be amplified by the normalization.
// ponytail: fixed .25m scale; parameterize only if lane widths vary.
inline double passingObservedDeficit(double dx,double dy,double cr,double sr,double side,double lane=.75){
 return std::max(0.,lane-side*(-sr*dx+cr*dy))/.25;
}
```

`predictive_critic.cpp`, replace lines 165-169:
```cpp
    const double deficit=adam_corridor_controller::passingObservedDeficit(
      data.trajectories.x(b,steps-1)-px,data.trajectories.y(b,steps-1)-py,cr,sr,side,preferred_distances[pi]);
    side_cost+=side_weight_*deficit*deficit;
```
Lines 165-168 (`future`, `ex`, `ey`, `lateral`) become unused, so delete them. The per-step `lateral_i` for heading stays unchanged.

Test, `test_predictive_gap.cpp`:
```cpp
TEST(PassingDeficit,NormalizedOneSidedSymmetricFinite){
 EXPECT_NEAR(35.*std::pow(passingObservedDeficit(1.,.665,1.,0.,1.,.80),2),10.206,1e-9);
 EXPECT_DOUBLE_EQ(passingObservedDeficit(1.,.80,1.,0.,1.,.80),0.);
 EXPECT_DOUBLE_EQ(passingObservedDeficit(1.,.95,1.,0.,1.,.80),0.);   // overshoot owns this
 EXPECT_NEAR(passingObservedDeficit(1.,-.665,1.,0.,-1.,.80),.54,1e-12); // mirror
 EXPECT_NEAR(passingObservedDeficit(3.,.665,1.,0.,1.,.80),.54,1e-12);   // along-invariant
 EXPECT_NEAR(passingObservedDeficit(1.,0.,1.,0.,1.,.80),3.2,1e-12);     // bounded
 EXPECT_TRUE(std::isfinite(35.*std::pow(passingObservedDeficit(1.,-1.1,1.,0.,1.,.80),2)));
}
```

**Risks:**
1. **Wall pinch.** Deficit and overshoot both pull toward .80, forming a steep V of about ±1.5 cost per cm. `side_blocked` only validates the .80 lane with ±.28 samples. With 2.5m inflation, CostCritic can still win near the wall and settle near .75. That outcome is acceptable, since the gap is .19.
2. **Early dive at acquisition.** Up to 358 is now on the table. The overshoot term (/.10) caps the dive. Watch the `mid=` yaw log for |yaw-axis| > .5 in the first second.
3. **Sign change from the observed line.** If the person's real lateral drift is toward the robot, the observed line under-reports it. The predictive gap cost still uses vy, so safety is unchanged.
4. **If the robot still settles near .70 after this,** the culprit is PathFollow `offset_from_furthest`. Lower PathFollow during commits only then, not now.

Skipped: heading blend change and weight retune. Add them only if logs show yaw locked parallel at offset < .75 after this fix.