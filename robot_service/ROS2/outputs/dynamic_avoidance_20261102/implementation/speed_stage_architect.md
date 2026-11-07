**Pick A: horizon-average deficit² stage cost.** Keep the endpoint term.

Why A over B:
- Evidence points to cause, not symptom. CollisionMonitor state empty, guard cap .45 not hit, offset .657 vs lane .8. Predictive gap cost brakes because lateral offset still short at conflict time. Endpoint-only deficit lets every MPPI iteration promise the lane "later". A stage term charges each step spent short, so reaching the lane early wins. Physical gap and critical clearance stay unchanged.
- B treats the symptom. Native `VelocityDeadbandCritic` with `deadband_velocities [.33,0,0]` penalizes every sample with vx<.33, including legit braking near the person, goal approach, and post-shim startup. That conflicts with "permit braking, goal slow". It would also fight the predictive gap cost while the lane is not reached, which can trade gap for speed. Round7 success does not prove the goal phase is safe at weight 35. Native-first applies only when native covers the need, and here it covers the wrong objective.

Change in `predictive_critic.cpp`, inside the existing horizon loop:

```diff
-    double h=0.,overshoot=0.;size_t hn=0;
+    double h=0.,overshoot=0.,stage=0.;size_t hn=0;
     for(size_t i=0;i<steps;i+=2){
      const double t=(i+1)*data.model_dt;
      const double hx=data.trajectories.x(b,i)-(px+p[2]*t),hy=data.trajectories.y(b,i)-(py+p[3]*t);
      const double lateral_i=side*(-sr*hx+cr*hy);
      overshoot=std::max(overshoot,adam_corridor_controller::passingObservedOvershoot(
        data.trajectories.x(b,i)-px,data.trajectories.y(b,i)-py,cr,sr,side,preferred_distances[pi]));
+     // Endpoint-only deficit lets receding horizons postpone the lane forever;
+     // charging every short step makes early lane arrival cheaper.
+     const double d=adam_corridor_controller::passingObservedDeficit(
+       data.trajectories.x(b,i)-px,data.trajectories.y(b,i)-py,cr,sr,side,preferred_distances[pi]);
+     stage+=d*d;
      h+=adam_corridor_controller::passingHeadingPenalty(data.trajectories.yaws(b,i),std::atan2(sr,cr),
        lateral_i,preferred_distances[pi]);++hn;
     }
     side_cost+=heading_weight_*h/std::max<size_t>(hn,1);
+    // ponytail: reuses side_weight_; add passing_stage_weight only if tuning needs it.
+    side_cost+=side_weight_*stage/std::max<size_t>(hn,1);
     side_cost+=side_weight_*overshoot*overshoot;
```

Add to `test_predictive_gap.cpp`:

```cpp
TEST(PassingDeficit,StageAverageRewardsEarlyLaneArrival){
 // Same endpoint on the .80 lane; early arrival must cost less than late.
 const double early[]{.40,.80,.80,.80},late[]{.40,.50,.60,.80};
 double e=0.,l=0.;
 for(size_t i=0;i<4;++i){
  e+=std::pow(passingObservedDeficit(1.,early[i],1.,0.,1.,.80),2);
  l+=std::pow(passingObservedDeficit(1.,late[i],1.,0.,1.,.80),2);
 }
 EXPECT_DOUBLE_EQ(passingObservedDeficit(1.,early[3],1.,0.,1.,.80),passingObservedDeficit(1.,late[3],1.,0.,1.,.80));
 EXPECT_LT(e,l);
}
```

Skipped: a separate stage weight. Add it if the stage term over-pulls toward the wall at weight 35 (watch overshoot and heading costs in the "best" log). If crawl remains with offset ≥.78, try B next with a small weight (≤5) and verify the goal approach.