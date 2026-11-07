**Decision:** use a minimal `CostCritic` subclass wrapper, then do one bounded opposing run. Do not ship a Stage B fix yet. Current evidence cannot attribute the failed batches to a cause, so any fix now would be a guess. The wrapper is enough to choose the fix. Installed APIs offer no cheaper route: the parent's per-trajectory mask is local, and the failed call throws before `visualize`.

## Implementation brief

### Wrapper design (`cost_diag_critic.cpp`, same plugin package)

```cpp
#include <algorithm>
#include <cmath>
#include <vector>
#include "nav2_mppi_controller/critics/cost_critic.hpp"
#include "pluginlib/class_list_macros.hpp"

namespace mppi::critics {
// ponytail: temporary diagnostic. Remove after one opposing run plus decision.
class CostDiagCritic : public CostCritic {
public:
 void score(CriticData & data) override {
  CostCritic::score(data);                       // exactly once, untouched
  if(!enabled_||!data.fail_flag)return;          // success path: zero extra work
  auto clock=parent_.lock()->get_clock();
  const double now=clock->now().seconds();
  ++fails_;
  if(now-last_log_<1.0&&now>=last_log_)return;   // max 1 Hz, rewind-safe
  last_log_=now;
  // Rescan reuses state the parent just set in this call: origin_/size_/
  // resolution_/possible_collision_cost_/is_tracking_unknown_. The MPPI
  // controller holds the costmap mutex for the whole optimize, so the snapshot
  // is identical. Strided subset only, not a second full batch scan.
  auto * cm=collision_checker_.getCostmap();
  const size_t B=data.trajectories.x.shape(0),S=data.trajectories.x.shape(1);
  const size_t st=trajectory_point_step_,L=S/st,stride=8;
  std::vector<size_t> hist(L+1,0);size_t n=0,j0=0,center_lethal=0,fp_only=0,oom=0,printed=0;
  for(size_t i=0;i<B;i+=stride,++n){
   for(size_t j=0;j<L;++j){
    const float x=data.trajectories.x(i,j*st),y=data.trajectories.y(i,j*st),th=data.trajectories.yaws(i,j*st);
    unsigned int mx=0,my=0;float c;
    const bool in=worldToMapFloat(x,y,mx,my);
    if(!in)c=255.f;else{c=static_cast<float>(cm->getCost(getIndex(mx,my)));if(c<1.f)continue;}
    if(!inCollision(c,x,y,th))continue;
    ++hist[j];if(j==0)++j0;
    if(!in)++oom;else if(c>=254.f)++center_lethal;else ++fp_only;
    if(printed++<5)RCLCPP_WARN(logger_,"COSTDIAG pt b=%zu j=%zu t=%.2f pose=(%.2f,%.2f,%.2f) cell=(%u,%u) in=%d center=%.0f",
      i,j,j*st*data.model_dt,x,y,th,mx,my,in?1:0,c);
    break;                                       // first collision, parent semantics
   }
  }
  const auto & p=data.state.pose.pose.position;
  unsigned int rx=0,ry=0;const bool rin=worldToMapFloat(p.x,p.y,rx,ry);
  const auto & q=data.state.pose.pose.orientation;
  const double yaw=std::atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));
  const double fp_now=collision_checker_.footprintCostAtPose(p.x,p.y,yaw,costmap_ros_->getRobotFootprint());
  std::string h;for(size_t j=0;j<L;++j)h+=std::to_string(hist[j])+(j+1<L?",":"");
  RCLCPP_WARN(logger_,"COSTDIAG fail now=%.3f fails=%zu B=%zu sampled=%zu j0=%zu center_lethal=%zu fp_only=%zu oom=%zu "
    "robot=(%.2f,%.2f,%.2f) v=%.2f fp_now=%.0f center_now=%u fp_mode=%d circ_cost=%.1f unk=%d hist_firstj=[%s]",
    now,fails_,B,n,j0,center_lethal,fp_only,oom,p.x,p.y,yaw,data.state.speed.linear.x,fp_now,
    rin?cm->getCost(rx,ry):255u,consider_footprint_?1:0,possible_collision_cost_,is_tracking_unknown_?1:0,h.c_str());
 }
private:
 double last_log_=-1e9;size_t fails_=0;
};
}
PLUGINLIB_EXPORT_CLASS(mppi::critics::CostDiagCritic,mppi::critics::CriticFunction)
```

Notes:
- **Plugin XML:** add a new class `mppi::critics::CostDiagCritic`. Do not alias the native `CostCritic` key, which would create a duplicate, ambiguous plugin.
- **Linking:** link `nav2_mppi_controller::mppi_critics`, or whatever target the installed CMake config exports.
- **Ordering:** `const size_t L=S/st` matches the parent's `floor(...)` truncation. Collision checks happen before the near-collision handling and the `continue` on free cells, as in the parent.

### Config
- Replace `"CostCritic"` with `"CostDiagCritic"` at the same index 1 of the critics list. Keep instance count one.
- Copy every key verbatim under `CostDiagCritic.`: `enabled`, `consider_footprint`, `cost_power`, `cost_weight`, `critical_cost`, `near_collision_cost`, `collision_cost`, `near_goal_distance`, `inflation_layer_name`, `trajectory_point_step`.
- **Defaults trap:** declare every key explicitly, even ones that were defaulted before. The wrapper inherits the same defaults, but explicit values make readback provable.

### The check (`check_costdiag.py`, run after bringup and after the run)

```python
import re, subprocess, sys, yaml
d = yaml.safe_load(subprocess.check_output(["ros2","param","dump","/controller_server"]))["/controller_server"]["ros__parameters"]
base = yaml.safe_load(open(sys.argv[1]))  # pre-change controller yaml
o = base["controller_server"]["ros__parameters"]["FollowPath"]["CostCritic"]
n = d["FollowPath"]["CostDiagCritic"]
for k, v in o.items(): assert n[k] == v, (k, v, n.get(k))
crit = d["FollowPath"]["critics"]
assert crit.index("CostDiagCritic") == 1 and "CostCritic" not in crit, crit
log = open(sys.argv[2]).read()
fails = len(re.findall(r"Optimizer fail to compute path", log))
assert fails == 0 or "COSTDIAG fail" in log, "native fail without wrapper record"
print("ok", fails)
```

Usage: `python3 check_costdiag.py nav2_params_before.yaml run.log`.

## Run
Do exactly one opposing run with the same scenario, seed, and speeds. Acceptance is unchanged: forward speed 0.3–0.6, straight 0.5–0.6, strict. Also re-run Stage A's 89 tests plus a straight-run regression to confirm the wrapper does not change behavior. Pair each `COSTDIAG fail` with the Stage A `ADAM diag` lines and the track message by sim time.

## Decision table after the run
| Evidence | Cause | Minimum fix |
|---|---|---|
| `j0≈sampled` and `fp_now>=254` | Current footprint already overlaps a LETHAL cell, from the frozen body disk or a wall. No candidate can escape. | Find the source of the lethal cell at the robot pose: dynamic body layer vs raw obstacle. Check the 0.4 disk's age and TTL against track position. Fix stale clearing in the marking layer, not the radius. |
| Histogram concentrated at small `j>0`, `center_lethal` dominant, cells near the track | The body disk blocks every sampled heading at current speed. Samples cannot reach the lateral lane in time. | Earlier lateral commit, i.e. a guidance deadline. Check whether the ±0.28 probe accepted a lane the oriented footprint cannot fit. |
| `fp_only` dominant, cells at the wall | Lane guidance pulls the footprint into the wall. The coarse probe approves geometry the oriented footprint rejects. | Make the lane probe use `footprintCostAtPose` along the anchored lane, so it uses the same predicate as native. Add an assert test on the probe. |
| `oom>0` dominant | Trajectories leave the local costmap. | Fix costmap size or rolling window. No critic change. |
| No `COSTDIAG fail` but native warn present | Pairing is broken, or the failure comes from another critic. | Stop and recheck the critic list. Only `CostCritic` and `ObstaclesCritic` write the flag. |

## Reviewer risks
- **Lock assumption:** the snapshot is identical only if `MPPIController::computeVelocityCommands` locks the costmap mutex. Verify in the 1.3.13 `controller.cpp` before trusting the cell data.
- **Strided subset:** sampling 1 in 8 gives a distribution only. `j0` and the histogram are not exact counts. That is acceptable for attribution; flag it in the report.
- **Retry overcount:** fallback retries re-score with `fail_flag` still set, so one control failure can produce multiple wrapper fail calls. The `fails_` counter overcounts; the 1 Hz throttle keeps the log readable.
- **`enabled_` gate:** the early return when disabled must stay.
- **ABI:** the subclass inherits protected members, so it depends on the installed 1.3.13 header ABI. Pin the version with a `package.xml` exec_depend version check.
- **Revert:** restore the native `CostCritic` name and params after the decision. Remove the class and plugin XML entry in the same change.

skipped: full-batch exact mask and per-cell layer attribution; add layer attribution only if the run shows a center-lethal cell near the track and stale clearing is ambiguous.