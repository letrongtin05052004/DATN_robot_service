**Verdict:** Fix crossing regression first, with a YAML-only change. Add overshoot term second, but your proposed scale is too weak.

## Change 1 (YAML only, do now)

**Shim: yes, but use threshold `.50`, not `.35`.**
- Initial diff `.79` exceeds `.50` with `.29` margin, so shim fires.
- `.35` sits close to SmacPlanner2D tangent jitter sampled at `forward_sampling_distance: 0.75`. Near-parallel starts would rotate needlessly.
- `rotate_to_heading_once: true` already blocks mid-avoid stops, so `.50` is safe.
- Disengage `.15` is fine. Rotation at `.4` rad/s with accel `.8` settles cleanly.

**Deadband: remove, do not drop to 15.**
- It is not the speed root cause. Min-gap `.101` was the CollisionMonitor APPROACH brake.
- It caused the Home oscillation. It penalizes every `vx<.33`, so MPPI cannot decelerate into `xy_goal_tolerance: 0.06` and cannot rotate slowly in place.
- At weight 15 it would still fight the goal approach, so a user stop-at-goal stays at risk.

```yaml
      VelocityDeadbandCritic:
        enabled: false
      # ...
      angular_dist_threshold: 0.5
      angular_disengage_threshold: 0.15
```

Also delete `VelocityDeadbandCritic` from `critics:` if you want zero overhead. `enabled: false` alone is enough.

**Runtime proof:** start from yaw π with first path `(7.95,10.45)` to `(7.7,10.696)`.
- Expect shim rotation logs, then MPPI handoff with `|yaw-2.35|<.15`.
- Expect no `yaw -2.63` stall and no progress-checker recovery.
- Then a parallel-start goal should show no shim rotation.
- Robot must reach the crossing trigger.

## Change 2 (after crossing proven): max-overshoot term

**Assessment:** Direction is correct. Endpoint one-sided plus averaged heading still lets a sample dive mid-horizon. Keep the endpoint term unchanged.

**Problem:** raw `35*(.86-.80)²` gives `.13`, which is noise next to PathFollow `10`. Normalize by `.10`, so `.06` overshoot costs `12.6`. Walls still come from CostCritic. This is a finite preference only.

`predictive_gap.hpp`:
```cpp
// Peak excess beyond the selected lane, normalized to .10m.
// ponytail: fixed .10 scale; make it a param if wall widths vary.
inline double overshootPenalty(double max_lateral,double lane){
 const double e=std::max(0.,max_lateral-lane)/.10;return e*e;
}
```

`predictive_critic.cpp`, inside the existing heading loop:
```cpp
    double h=0.,peak=-1e9;size_t hn=0;
    for(size_t i=0;i<steps;i+=2){
     const double t=(i+1)*data.model_dt;
     const double hx=data.trajectories.x(b,i)-(px+p[2]*t),hy=data.trajectories.y(b,i)-(py+p[3]*t);
     const double lat_i=side*(-sr*hx+cr*hy);peak=std::max(peak,lat_i);
     h+=adam_corridor_controller::passingHeadingPenalty(data.trajectories.yaws(b,i),std::atan2(sr,cr),
       lat_i,preferred_distances[pi]);++hn;
    }
    side_cost+=heading_weight_*h/std::max<size_t>(hn,1);
    side_cost+=side_weight_*adam_corridor_controller::overshootPenalty(peak,preferred_distances[pi]);
```

Test:
```cpp
TEST(PassingLane,MidHorizonOvershootPenalizedNotInsideLane){
 EXPECT_DOUBLE_EQ(overshootPenalty(.80,.80),0.);
 EXPECT_DOUBLE_EQ(overshootPenalty(.50,.80),0.);
 EXPECT_NEAR(overshootPenalty(.86,.80),.36,1e-9);
}
```

Skipped: lane-selection footprint check `>=254` versus inscribed `253`. Add it if overshoot persists above `.83` after change 2.