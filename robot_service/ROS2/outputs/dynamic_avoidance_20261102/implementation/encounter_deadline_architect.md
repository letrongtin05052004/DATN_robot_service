**Root cause:** endpoint deficit is scored at `steps-1`, which is always about 2.4 s ahead. That target recedes every cycle, so MPPI keeps promising the lane later and is never forced to reach it. Crawling helps that game because it delays the real longitudinal overlap. The fix is to score the deficit at a deadline taken from measured state, not from each candidate's rollout.

**Field check, verify in installed headers first:**
```bash
grep -n "speed\|vx" $(ros2 pkg prefix nav2_mppi_controller)/include/nav2_mppi_controller/models/state.hpp
```
- `data.state.vx` is a per-candidate sampled tensor (batch×steps). Don't use it: it is the same crawl channel.
- `data.state.speed` is a `geometry_msgs::msg::Twist` holding measured odom, in the **base frame**. Use it. Rotate by `yaw0` into the costmap global frame, then project onto the frozen axis `(cr,sr)`.
- Tracks, trajectories and pose already share `getGlobalFrameID()` because the callback enforces it. No extra TF is needed.
- If your distro's `State` has no `speed`, fall back to differencing `data.state.pose` between cycles. Don't fall back to `cvx`.

**Header additions** (pure functions):
```cpp
// Encounter deadline from CURRENT measured state only. Candidates cannot move it.
// front: body ahead along frozen axis (centre-centre). overlap=.27+.30+.10.
// ponytail: constant-velocity closing; one-cycle lag on measured ego speed.
inline double encounterDeadline(double front,double ego_along,double body_along,double horizon,double overlap=.67){
 const double closing=std::max(.3,ego_along)+std::max(0.,-body_along);
 return std::clamp((front-overlap)/closing,.3,std::max(.3,horizon));
}
inline size_t deadlineIndex(double t,double dt,size_t steps){
 if(steps==0||dt<=0.)return 0;
 const long k=std::lround(t/dt)-1;
 return static_cast<size_t>(std::clamp<long>(k,0,static_cast<long>(steps)-1));
}
// Measured base-frame vx/vy rotated to global, projected on axis.
inline double egoAlong(double vx,double vy,double yaw,double cr,double sr){
 const double c=std::cos(yaw),s=std::sin(yaw);
 return cr*(c*vx-s*vy)+sr*(s*vx+c*vy);
}
```

**Critic diff:**
```cpp
// initialize():
param(deadline_lane_,"deadline_lane",false);
// member:
bool deadline_lane_=false;

// in score(), before batch loop, per track pi (vectors sized like preferred_*):
std::vector<size_t> deadline_k(tracks.size(),steps-1);
if(deadline_lane_){
 const double horizon=steps*data.model_dt;
 for(size_t pi=0;pi<tracks.size();++pi){
  const auto & p=tracks[pi];const double cr=preferred_cr[pi],sr=preferred_sr[pi];
  if(cr==0.&&sr==0.)continue;
  const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
  const double front=cr*(px-rx)+sr*(py-ry);
  const double ego=adam_corridor_controller::egoAlong(data.state.speed.linear.x,data.state.speed.linear.y,yaw0,cr,sr);
  const double t=adam_corridor_controller::encounterDeadline(front,ego,cr*p[2]+sr*p[3],horizon);
  deadline_k[pi]=adam_corridor_controller::deadlineIndex(t,data.model_dt,steps);
 }
}

// replace endpoint deficit:
const size_t k=deadline_k[pi];
const double deficit=adam_corridor_controller::passingObservedDeficit(
  data.trajectories.x(b,k)-px,data.trajectories.y(b,k)-py,cr,sr,side,preferred_distances[pi]);
```
- A far body clamps to the horizon, so `k=steps-1` and today's behaviour is unchanged.
- With the flag off, `k=steps-1` everywhere, so the change is bit-identical to the current build.
- Hard collision, gap cost, overshoot, heading and the no-free-path stop are untouched.

**Why crawling can't game it:** `k` depends only on measured speed and observed gap. The `.3` floor means real slowing below 0.3 m/s cannot stretch the deadline either. The body's closing term is independent of ego. Reject the "score at the candidate's closest approach" alternative: it is candidate-dependent, which is the same crawl loophole.

**Log line** for best sample, needed to make the result measurable:
```cpp
RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM deadline: front=%.2f k=%zu t=%.2f lat_k=%.2f lane=%.2f",...);
```

**Pass criterion:** at the first cycle where `front<=.67`, actual lateral to the observed line is ≥ the selected lane. Hold that over N trials, alongside the existing gap/proactive/no-fullstop/goal checks.

In the round-13 log the last active line shows robot `(2.34,.28)` against body `(2.39,-.52)`. Lateral is .80 there, but front is only .05, so it is already past overlap. Your criterion asks for that lateral **earlier**, at `front=.67`.

**Regression file** `test/test_deadline.cpp`, plain asserts:
```cpp
#include <cassert>
#include "adam_corridor_controller/predictive_gap.hpp"
using namespace adam_corridor_controller;
int main(){
 // time: 2.67m gap, ego .3, body -.3 closing => 2.0/.6=3.33 -> clamp horizon 2.4
 assert(std::abs(encounterDeadline(2.67,.3,-.3,2.4)-2.4)<1e-9);
 assert(std::abs(encounterDeadline(1.27,.3,-.3,2.4)-1.0)<1e-9);
 // crawl cannot extend: ego .05 floored to .3
 assert(encounterDeadline(1.27,.05,-.3,2.4)==encounterDeadline(1.27,.3,-.3,2.4));
 // already overlapping => minimum deadline
 assert(encounterDeadline(.5,.3,-.3,2.4)==.3);
 // stopped body: no body closing term
 assert(std::abs(encounterDeadline(1.27,.3,0.,2.4)-2.0)<1e-9);
 // receding body adds no closing
 assert(encounterDeadline(1.27,.3,.2,2.4)==encounterDeadline(1.27,.3,0.,2.4));
 // axis: base vx .4 at yaw pi/2 projects fully on +y, zero on +x
 assert(std::abs(egoAlong(.4,0.,M_PI/2,0.,1.)-.4)<1e-9);
 assert(std::abs(egoAlong(.4,0.,M_PI/2,1.,0.))<1e-9);
 // index mapping and bounds
 assert(deadlineIndex(1.0,.05,48)==19);
 assert(deadlineIndex(99.,.05,48)==47);
 assert(deadlineIndex(.01,.05,48)==0);
 // crossing body: zero axis gives no axis-aligned acquisition (existing gate)
 assert(!passingAxisAligned(0.,1.,1.,0.));
}
```
Wire it with `ament_add_gtest`, or a plain `add_executable` plus `add_test`.

Skipped: deadline smoothing and oncoming lateral velocity in the closing term. Add them when the logs show `k` jitter of more than 3 steps between cycles.

This is a cost shaping, not a physical guarantee. MPPI can still trade the term away against other critics, so the no-free-path stop stays the safety net.