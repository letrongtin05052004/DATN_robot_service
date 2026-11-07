#include <chrono>
#include <mutex>
#include <vector>
#include <array>
#include <sstream>
#include <iomanip>
#include <cmath>
#include <algorithm>
#include <string>
#include <limits>
#include <cfloat>
#include "nav2_mppi_controller/critic_function.hpp"
#include "nav2_mppi_controller/critics/cost_critic.hpp"
#include "nav2_costmap_2d/cost_values.hpp"
#include "std_msgs/msg/float64_multi_array.hpp"
#include "pluginlib/class_list_macros.hpp"
#include "adam_corridor_controller/predictive_gap.hpp"

namespace adam_corridor_controller {

enum class BatchClass : uint8_t {
 FREE = 0,
 COLLISION = 1,
 AMBIGUOUS = 2
};

enum class MaskInvalidReason : uint8_t {
 NONE = 0,
 DISABLED = 1,
 NOT_POWER1 = 2,
 INVALID_PARAMS = 3,
 ALLOCATION_FAILED = 4,
 NONFINITE_INPUT = 5,
 PRECISION_LIMIT = 6,
 DIMENSION_MISMATCH = 7,
 AMBIGUOUS_BATCH = 8,
 PARENT_FAILED = 9
};

enum class AdamObservationStatus : uint8_t {
 NOT_OBSERVED = 0,
 DISABLED = 1,
 NO_TRACKS = 2,
 STALE_TRACK = 3,
 SHORT_HORIZON = 4,
 SCORED = 5
};

inline const char * maskInvalidReasonToString(MaskInvalidReason r) {
 switch (r) {
  case MaskInvalidReason::NONE: return "NONE";
  case MaskInvalidReason::DISABLED: return "DISABLED";
  case MaskInvalidReason::NOT_POWER1: return "NOT_POWER1";
  case MaskInvalidReason::INVALID_PARAMS: return "INVALID_PARAMS";
  case MaskInvalidReason::ALLOCATION_FAILED: return "ALLOCATION_FAILED";
  case MaskInvalidReason::NONFINITE_INPUT: return "NONFINITE_INPUT";
  case MaskInvalidReason::PRECISION_LIMIT: return "PRECISION_LIMIT";
  case MaskInvalidReason::DIMENSION_MISMATCH: return "DIMENSION_MISMATCH";
  case MaskInvalidReason::AMBIGUOUS_BATCH: return "AMBIGUOUS_BATCH";
  case MaskInvalidReason::PARENT_FAILED: return "PARENT_FAILED";
  default: return "UNKNOWN";
 }
}

inline const char * adamObservationStatusToString(AdamObservationStatus s) {
 switch (s) {
  case AdamObservationStatus::NOT_OBSERVED: return "NOT_OBSERVED";
  case AdamObservationStatus::DISABLED: return "DISABLED";
  case AdamObservationStatus::NO_TRACKS: return "NO_TRACKS";
  case AdamObservationStatus::STALE_TRACK: return "STALE_TRACK";
  case AdamObservationStatus::SHORT_HORIZON: return "SHORT_HORIZON";
  case AdamObservationStatus::SCORED: return "SCORED";
  default: return "UNKNOWN";
 }
}

struct GuidanceTrackContext {
 bool committed = false;
 bool matched = false;
 bool valid = false;
 double side = 0.0;
 double distance = 0.0;
 double live_x = 0.0;
 double live_y = 0.0;
 double anchor = 0.0;
};

struct AdamObservation {
 uint64_t wrapper_seq = 0;
 double sim_time = 0.0;
 const void * owner = nullptr;
 AdamObservationStatus status = AdamObservationStatus::NOT_OBSERVED;
 bool mask_valid = false;
 bool mixed = false;
 bool collision_wins = false;
 size_t n_coll = 0;
 size_t n_free = 0;
 double min_coll = 0.0;
 double min_free = 0.0;
 double gap = 0.0;
 size_t best_coll_rank = 0;
 size_t track_count = 0;
 bool multi_track_limited = false;
 GuidanceTrackContext track0;
};

struct NativeMaskRecord {
 uint64_t seq = 0;
 double stamp = 0.0;
 const void * owner = nullptr;
 const float * costs_ptr = nullptr;
 size_t batch_size = 0;
 bool consumed = false;
 bool valid = false;
 MaskInvalidReason invalid_reason = MaskInvalidReason::NONE;
 double weight_n = 0.0;
 double C = 0.0;
 double F = 0.0;
 double T = 0.0;
 double min_delta = 0.0;
 double max_delta = 0.0;
 std::vector<BatchClass> mask;
};

struct DiagClassificationParams {
 bool enabled = true;
 unsigned int cost_power = 1;
 float weight = 0.0f;
 float critical_cost = 0.0f;
 float collision_cost = 0.0f;
 unsigned int trajectory_point_step = 1;
 size_t steps = 0;
 size_t batches = 0;
};

inline void computeNativeClassification(
  const DiagClassificationParams & p,
  const float * pre_costs,
  const float * post_costs,
  NativeMaskRecord & out)
{
 out.valid = false;
 out.mask.clear();
 out.min_delta = 0.0;
 out.max_delta = 0.0;

 if (!p.enabled) {
  out.invalid_reason = MaskInvalidReason::DISABLED;
  return;
 }
 if (p.cost_power != 1) {
  out.invalid_reason = MaskInvalidReason::NOT_POWER1;
  return;
 }
 if (p.trajectory_point_step == 0 || p.steps == 0 || p.batches == 0) {
  out.invalid_reason = MaskInvalidReason::INVALID_PARAMS;
  return;
 }
 const double L = std::floor(static_cast<double>(p.steps) / static_cast<double>(p.trajectory_point_step));
 if (L <= 0.0) {
  out.invalid_reason = MaskInvalidReason::INVALID_PARAMS;
  return;
 }
 if (!pre_costs || !post_costs) {
  out.invalid_reason = MaskInvalidReason::ALLOCATION_FAILED;
  return;
 }

 const double w_n = static_cast<double>(p.weight);
 if (!std::isfinite(w_n) || !std::isfinite(p.collision_cost) || !std::isfinite(p.critical_cost)) {
  out.invalid_reason = MaskInvalidReason::NONFINITE_INPUT;
  return;
 }

 const double C = static_cast<double>(p.collision_cost) * w_n / L;
 const double F = std::max(static_cast<double>(p.critical_cost), 255.0) * w_n;
 const double T = (C + F) / 2.0;
 out.weight_n = w_n;
 out.C = C;
 out.F = F;
 out.T = T;

 out.mask.resize(p.batches, BatchClass::AMBIGUOUS);
 double max_tol = 0.0;
 size_t n_ambiguous = 0;
 double min_d = 1e18;
 double max_d = -1e18;

 for (size_t b = 0; b < p.batches; ++b) {
  const float pre = pre_costs[b];
  const float post = post_costs[b];
  if (!std::isfinite(pre) || !std::isfinite(post)) {
   out.invalid_reason = MaskInvalidReason::NONFINITE_INPUT;
   return;
  }
  const float d = post - pre;
  if (!std::isfinite(d)) {
   out.invalid_reason = MaskInvalidReason::NONFINITE_INPUT;
   return;
  }
  min_d = std::min(min_d, static_cast<double>(d));
  max_d = std::max(max_d, static_cast<double>(d));

  const float max_mag = std::max(std::abs(pre), std::abs(post));
  const float tol = 8.0f * FLT_EPSILON * max_mag + 1e-3f;
  max_tol = std::max(max_tol, static_cast<double>(tol));

  if (d >= -tol && d <= static_cast<float>(F) + tol) {
   out.mask[b] = BatchClass::FREE;
  } else if (std::abs(d - static_cast<float>(C)) <= tol) {
   out.mask[b] = BatchClass::COLLISION;
  } else {
   out.mask[b] = BatchClass::AMBIGUOUS;
   ++n_ambiguous;
  }
 }

 out.min_delta = (min_d <= max_d) ? min_d : 0.0;
 out.max_delta = (min_d <= max_d) ? max_d : 0.0;

 if (C - F <= 4.0 * max_tol) {
  out.invalid_reason = MaskInvalidReason::PRECISION_LIMIT;
  return;
 }
 if (n_ambiguous > 0) {
  out.invalid_reason = MaskInvalidReason::AMBIGUOUS_BATCH;
  return;
 }

 out.valid = true;
 out.invalid_reason = MaskInvalidReason::NONE;
}

struct MaskAcceptResult {
 bool accepted = false;
 const char * reject_reason = "NONE";
 NativeMaskRecord record;
};

inline MaskAcceptResult tryAcceptMask(
  NativeMaskRecord & current_mask,
  const void * owner,
  const float * costs_ptr,
  size_t batch_size)
{
 MaskAcceptResult res;
 if (current_mask.consumed) {
  res.reject_reason = "ALREADY_CONSUMED";
  return res;
 }
 if (!owner || current_mask.owner != owner) {
  res.reject_reason = "OWNER_MISMATCH";
  return res;
 }
 if (!costs_ptr || current_mask.costs_ptr != costs_ptr) {
  res.reject_reason = "COSTS_PTR_MISMATCH";
  return res;
 }
 if (batch_size == 0 || current_mask.batch_size != batch_size) {
  res.reject_reason = "BATCH_SIZE_MISMATCH";
  return res;
 }
 current_mask.consumed = true;
 res.accepted = true;
 res.record = current_mask;
 return res;
}

struct AdamBatchMetrics {
 bool valid = false;
 bool mixed = false;
 bool collision_wins = false;
 size_t n_coll = 0;
 size_t n_free = 0;
 double min_coll = 0.0;
 double min_free = 0.0;
 double gap = 0.0;
 size_t best_coll_rank = 0;
};

template <typename CostsAccessor>
inline AdamBatchMetrics evaluateAdamBatchMetrics(
  const NativeMaskRecord & mask_rec,
  size_t batches,
  CostsAccessor costs)
{
 AdamBatchMetrics m;
 if (!mask_rec.valid || mask_rec.mask.size() != batches || batches == 0) {
  return m;
 }

 double min_coll = 1e18;
 double min_free = 1e18;
 size_t n_coll = 0;
 size_t n_free = 0;

 for (size_t b = 0; b < batches; ++b) {
  const float c = costs(b);
  if (!std::isfinite(c)) {
   return m;
  }
  if (mask_rec.mask[b] == BatchClass::COLLISION) {
   ++n_coll;
   if (c < min_coll) min_coll = c;
  } else if (mask_rec.mask[b] == BatchClass::FREE) {
   ++n_free;
   if (c < min_free) min_free = c;
  }
 }

 if (n_coll == 0 || n_free == 0) {
  m.valid = true;
  m.mixed = false;
  m.n_coll = n_coll;
  m.n_free = n_free;
  return m;
 }

 m.valid = true;
 m.mixed = true;
 m.n_coll = n_coll;
 m.n_free = n_free;
 m.min_coll = min_coll;
 m.min_free = min_free;
 m.gap = min_coll - min_free;
 m.collision_wins = (min_coll <= min_free);

 size_t rank = 0;
 for (size_t b = 0; b < batches; ++b) {
  if (costs(b) < min_coll) {
   ++rank;
  }
 }
 m.best_coll_rank = rank;
 return m;
}

struct DiagSyncManager {
 std::mutex mtx;
 uint64_t current_seq = 0;
 NativeMaskRecord current_mask;
 AdamObservation last_adam_obs;
 bool has_adam_obs = false;
};

inline DiagSyncManager g_diag_sync;

} // namespace adam_corridor_controller

namespace mppi::critics {
class AdamPredictiveCritic : public CriticFunction {
public:
 void initialize() override {
  auto param=parameters_handler_->getParamGetter(name_);
  param(weight_,"cost_weight",20.);param(preferred_,"preferred_clearance",.70);
  param(side_weight_,"passing_side_weight",35.);param(side_distance_,"passing_clearance",.80);
  param(heading_weight_,"passing_heading_weight",12.);
  param(critical_,"critical_clearance",.10);param(radius_,"person_radius",.30);param(ttl_,"ttl",.6);
  auto node=parent_.lock();clock_=node->get_clock();
  subscription_=node->create_subscription<std_msgs::msg::Float64MultiArray>("/dynamic_obstacle_tracks",rclcpp::QoS(1),
   [this](std_msgs::msg::Float64MultiArray::SharedPtr msg){
    // Contract: fixed-frame label and [stamp_s, x,y,vx,vy,confirmation_age ...].
    if(msg->layout.dim.empty()||msg->layout.dim[0].label!=costmap_ros_->getGlobalFrameID()||msg->data.empty()||msg->data.size()>121||(msg->data.size()-1)%5)return;
    for(double v:msg->data)if(!std::isfinite(v))return;
    std::lock_guard<std::mutex> lock(mutex_);stamp_=msg->data[0];++received_;tracks_.clear();
    for(size_t i=1;i+4<msg->data.size();i+=5){
     const auto & a=msg->data;double speed=std::hypot(a[i+2],a[i+3]);
     if(a[i+4]<.45||speed>1.5)continue;
     tracks_.push_back({a[i],a[i+1],a[i+2],a[i+3],msg->data[0]-a[i+4]});
    }
   });
  RCLCPP_INFO(logger_,"ADAM time-aware MPPI critic ready in %s",costmap_ros_->getGlobalFrameID().c_str());
 }
 void score(CriticData & data) override {
  const void * owner = static_cast<const void *>(&data);
  size_t batches = 0;
  size_t steps = 0;
  const float * costs_ptr = nullptr;
  const double diag_now = clock_ ? clock_->now().seconds() : 0.0;
  adam_corridor_controller::MaskAcceptResult mask_accept;

  try {
   if (data.trajectories.x.dimension() == 2 && data.costs.dimension() == 1) {
    batches = data.trajectories.x.shape(0);
    steps = data.trajectories.x.shape(1);
    if (batches > 0 && steps > 0 && data.costs.size() == batches) {
     costs_ptr = &data.costs(0);
    }
   }
   if (costs_ptr != nullptr && batches > 0) {
    std::lock_guard<std::mutex> lock(adam_corridor_controller::g_diag_sync.mtx);
    mask_accept = adam_corridor_controller::tryAcceptMask(
      adam_corridor_controller::g_diag_sync.current_mask, owner, costs_ptr, batches);
   } else {
    mask_accept.accepted = false;
    mask_accept.reject_reason = "DIMENSION_MISMATCH";
   }
  } catch (...) {
   mask_accept.accepted = false;
   mask_accept.reject_reason = "SYNC_EXCEPTION";
  }

  auto record_exit = [&](adam_corridor_controller::AdamObservationStatus status) {
   try {
    adam_corridor_controller::AdamObservation obs;
    obs.wrapper_seq = mask_accept.accepted ? mask_accept.record.seq : 0;
    obs.sim_time = diag_now;
    obs.owner = owner;
    obs.status = status;
    obs.mask_valid = mask_accept.accepted && mask_accept.record.valid;
    obs.track_count = 0;
    obs.multi_track_limited = false;
    {
     std::lock_guard<std::mutex> lock(adam_corridor_controller::g_diag_sync.mtx);
     adam_corridor_controller::g_diag_sync.last_adam_obs = obs;
     adam_corridor_controller::g_diag_sync.has_adam_obs = true;
    }
   } catch (...) {}
  };

  if(!enabled_){
   record_exit(adam_corridor_controller::AdamObservationStatus::DISABLED);
   return;
  }
  std::vector<std::array<double,5>> tracks;double age;size_t received;
  {std::lock_guard<std::mutex> lock(mutex_);tracks=tracks_;received=received_;age=clock_->now().seconds()-stamp_;}
  if(tracks.empty()||age<-.1||age>ttl_){
   commits_.clear();last_score_time_=-1e9;
   const auto status = tracks.empty()
     ? adam_corridor_controller::AdamObservationStatus::NO_TRACKS
     : adam_corridor_controller::AdamObservationStatus::STALE_TRACK;
   record_exit(status);
   RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict idle: received=%zu tracks=%zu age=%.3f",received,tracks.size(),age);return;
  }
  const double now=clock_->now().seconds();
  if(adam_corridor_controller::timeRewound(last_score_time_,now))commits_.clear();
  last_score_time_=now;
  const double gx=data.goal.position.x,gy=data.goal.position.y;
  const auto & gq=data.goal.orientation;
  const double gyaw=std::atan2(2*(gq.w*gq.z+gq.x*gq.y),1-2*(gq.y*gq.y+gq.z*gq.z));
  if(goal_seen_&&adam_corridor_controller::goalChanged(goal_x_,goal_y_,gx,gy,goal_yaw_,gyaw))commits_.clear();
  goal_x_=gx;goal_y_=gy;goal_yaw_=gyaw;goal_seen_=true;
  double path_tx=0.,path_ty=0.;
  if(data.path.x.size()>1){
   const size_t b=std::min<size_t>(data.path.x.size()-1,30);
   path_tx=data.path.x(b)-data.path.x(0);path_ty=data.path.y(b)-data.path.y(0);
  }
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict active: received=%zu tracks=%zu age=%.3f robot=(%.2f,%.2f) first=(%.2f,%.2f;v%.2f,%.2f) traj0=(%.2f,%.2f)",received,tracks.size(),age,data.state.pose.pose.position.x,data.state.pose.pose.position.y,tracks[0][0],tracks[0][1],tracks[0][2],tracks[0][3],data.trajectories.x(0,0),data.trajectories.y(0,0));
  // Endpoint and deadline indices need a real horizon; a one-step trajectory
  // has no plan to grade.
  if(steps<2){
   record_exit(adam_corridor_controller::AdamObservationStatus::SHORT_HORIZON);
   return;
  }
  const auto & q=data.state.pose.pose.orientation;
  const double yaw0=std::atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));
  const double rx=data.state.pose.pose.position.x,ry=data.state.pose.pose.position.y;
  double map_yaw=0.;bool axis_frame_ready=false;
  try {
   const auto t=costmap_ros_->getTfBuffer()->lookupTransform(
     costmap_ros_->getGlobalFrameID(),"map",tf2::TimePointZero);
   const auto & q=t.transform.rotation;
   map_yaw=std::atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));
   axis_frame_ready=true;
  } catch(const tf2::TransformException &) {}
  auto corridor_axis=[&](const std::array<double,5> & p){
   // Both branches need the map frame: the moving axis and the stopped
   // map-cardinal fallback are both expressed relative to map.
   if(!axis_frame_ready)return std::array<double,2>{0.,0.};
   auto axis=adam_corridor_controller::passingAxis(p[2],p[3],map_yaw,path_tx,path_ty);
   // A crossing body's axis is perpendicular to the planned corridor: it must
   // keep gap cost only and never acquire a passing commit mid-turn.
   if(std::hypot(p[2],p[3])>=.15&&
      !adam_corridor_controller::passingAxisAligned(axis[0],axis[1],path_tx,path_ty))
    return std::array<double,2>{0.,0.};
   return axis;
  };
  // Choose the passing side from sensed free space, not only ego lateral
  // position. The nearest side may lead directly into the corridor wall.
  std::vector<double> preferred_sides,preferred_distances,preferred_cr,preferred_sr,preferred_anchor;
  std::vector<bool> preferred_valid,preferred_committed;
  auto * map=costmap_ros_->getCostmap();
  commits_.erase(std::remove_if(commits_.begin(),commits_.end(),[&](const adam_corridor_controller::PassingState & q){return now-q.last>ttl_;}),commits_.end());
  for(const auto & p:tracks){
   const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
   const auto free_axis=corridor_axis(p);double cr=free_axis[0],sr=free_axis[1];
   adam_corridor_controller::PassingState * matched=nullptr;
   for(auto & q:commits_){
    if(adam_corridor_controller::commitMatches(p[4],px,py,p[2],p[3],now,q.born,q.x,q.y,q.vx,q.vy,q.last)){
     matched=&q;break;
    }
   }
   // Settle the route reference BEFORE prepare() ends the epoch, while the
   // committed axis is still the frozen one and the body is still far. prepare
   // then validates the epoch; a reset discards the settled anchor with it.
   if(matched)matched->settleAnchor(px,py,now,matched->cr*(px-rx)+matched->sr*(py-ry));
   if(matched && !matched->prepare(now,gx,gy,false,ttl_,gyaw))matched=nullptr;
   const bool committed=matched!=nullptr;
   if(matched){
    // Freeze the committed axis before lane/side checks. Recomputing it here
    // lets a stopping person flip the axis and select the opposite side.
    matched->touch(px,py,p[2],p[3],now);
    cr=matched->cr;sr=matched->sr;
   }
   // Freeze the body line's lateral offset for the commit so raw body jitter
   // cannot reselect the passing lane between cycles. The live frame keeps the
   // physical wall checks honest.
   // ponytail: anchor fixed per commit; upgrade only with sustained lateral
   // runtime evidence.
   const double anchor=matched?matched->anchor:-sr*px+cr*py;
   const std::array<double,2> fb=adam_corridor_controller::anchoredBody(px,py,cr,sr,anchor);
   double side=(-sr*(rx-px)+cr*(ry-py))>=0.?1.:-1.;
   auto probe=[&](double bx,double by,double sign,double distance){
    for(double along:{-.30,0.,.30})for(double lateral:{-.28,0.,.28}){
     const double shift=(bx-rx)*cr+(by-ry)*sr-1.;
     double x=bx-shift*cr+along*cr-sr*(sign*distance+lateral);
     double y=by-shift*sr+along*sr+cr*(sign*distance+lateral);
     unsigned int mx,my;
     const bool inside=map->worldToMap(x,y,mx,my);
     if(!inside || map->getCost(mx,my)>=254){
      RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM lane blocked: side=%.0f distance=%.2f probe=(%.2f,%.2f) inside=%d cost=%u robot=(%.2f,%.2f) body=(%.2f,%.2f)",sign,distance,x,y,inside,static_cast<unsigned int>(inside?map->getCost(mx,my):255),rx,ry,bx,by);
      return true;
     }
    }
    return false;
   };
   // Dual validation: the live probe guards the physical footprint, and a
   // committed lane also keeps its frozen-frame probe, so either block vetoes.
   auto side_blocked=[&](double sign,double distance){
    return probe(px,py,sign,distance)||(committed&&probe(fb[0],fb[1],sign,distance));
   };
   const double occupied_side=side;
   double selected_distance=side_distance_;bool valid=false;
   if(matched){
    // Revalidate the physical committed lane in the frozen frame. If it is
    // blocked, try shallower lanes on the same side, then pass no preference.
    auto keep=adam_corridor_controller::reuseCommit(matched->side,matched->distance,1.,side_distance_,side_blocked);
    if(keep.valid && keep.side!=matched->side)
     RCLCPP_WARN(logger_,"ADAM lane changed: old=%.0f new=%.0f robot=(%.2f,%.2f) body=(%.2f,%.2f)",matched->side,keep.side,rx,ry,px,py);
    if(keep.valid){
     side=keep.side;selected_distance=keep.distance;valid=(cr!=0.||sr!=0.);
     matched->commit(side,selected_distance,matched->born,px,py,p[2],p[3],now,cr,sr,gx,gy,gyaw);
    }
   } else {
    auto lane=adam_corridor_controller::passingLane(side,side_distance_,side_blocked);
    // Only a body that is already a valid passing subject on its free axis may
    // acquire a commit. Crossing/non-oncoming bodies keep gap cost only.
    if(lane.available && (cr!=0.||sr!=0.) && commits_.size()<24 &&
       adam_corridor_controller::passingCorridor(rx,ry,px,py,p[2],p[3],cr,sr,yaw0,radius_)){
     side=lane.side;selected_distance=lane.distance;valid=true;
     adam_corridor_controller::PassingState entry;
     entry.commit(side,selected_distance,p[4],px,py,p[2],p[3],now,cr,sr,gx,gy,gyaw);
     commits_.push_back(entry);
     RCLCPP_INFO(logger_,"ADAM passing commit: body=(%.2f,%.2f) axis=(%.2f,%.2f) occupied=%.0f selected=%.0f distance=%.2f",px,py,cr,sr,occupied_side,side,selected_distance);
    }
   }
   preferred_sides.push_back(side);preferred_distances.push_back(selected_distance);
   preferred_cr.push_back(cr);preferred_sr.push_back(sr);
   preferred_anchor.push_back(anchor);
   preferred_valid.push_back(valid);preferred_committed.push_back(committed);
  }
  // Cruise gate: one physical passing subject with a valid preferred lane and
  // the existing corridor gate. Crossing/invalid/free-axis bodies never enable
  // it, so all-blocked candidates stay free to stop.
  bool passing=false;
  for(size_t pi=0;pi<tracks.size()&&!passing;++pi){
   const auto & p=tracks[pi];
   if(!preferred_valid[pi])continue;
   const double cr=preferred_cr[pi],sr=preferred_sr[pi];
   if(cr==0.&&sr==0.)continue;
   const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
   passing=adam_corridor_controller::passingCorridor(
     rx,ry,px,py,p[2],p[3],cr,sr,yaw0,radius_,preferred_committed[pi]);
  }
  // Veto cruise for ANY nearby track with real transverse motion, preferred or
  // not: a stopped body can acquire a passing commit before it crosses, and a
  // committed passing gate ignores classification. Scan all tracks, no break.
  // The crossing frame must be the SAME map-cardinal snap the passing
  // classification uses, not the raw curved-start chord: a curved path chord
  // projects oncoming along-corridor motion onto a fake crossing. Fail closed
  // (veto) when the map frame or a decisive cardinal is unavailable.
  bool crossing_veto=true;
  std::array<double,2> va{0.,0.};
  if(axis_frame_ready)va=adam_corridor_controller::corridorAxis(-path_tx,-path_ty,map_yaw);
  if(axis_frame_ready&&(va[0]!=0.||va[1]!=0.)){
   crossing_veto=false;
   for(const auto & p:tracks){
    const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
    if(adam_corridor_controller::crossingAhead(rx,ry,px,py,p[2],p[3],va[0],va[1])){
     crossing_veto=true;break;
    }
   }
  }
  // Evaluated once per cycle, outside the batch loop. Goal-far, path-aligned,
  // passing and no crossing veto: goal approach, startup turns and cut-ins stop.
  const bool cruise_active=adam_corridor_controller::cruiseActive(
    passing&&!crossing_veto,std::hypot(gx-rx,gy-ry),std::cos(yaw0),std::sin(yaw0),path_tx,path_ty);
  // One deadline per track, from the measured current speed (not a sampled
  // tensor): the deficit is graded where the observed body line reaches the
  // .67m gap, so slowing down no longer pushes the goalpost ahead.
  std::vector<size_t> deadline(tracks.size(),steps-1);
  {
   const double evx=std::cos(yaw0)*data.state.speed.linear.x-std::sin(yaw0)*data.state.speed.linear.y;
   const double evy=std::sin(yaw0)*data.state.speed.linear.x+std::cos(yaw0)*data.state.speed.linear.y;
   for(size_t pi=0;pi<tracks.size();++pi){
    const double cr=preferred_cr[pi],sr=preferred_sr[pi];
    if((cr==0.&&sr==0.)||!preferred_valid[pi])continue;
    const auto & p=tracks[pi];
    const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
    deadline[pi]=adam_corridor_controller::deadlineIndex(
      cr*(px-rx)+sr*(py-ry),cr*evx+sr*evy,cr*p[2]+sr*p[3],data.model_dt,steps);
   }
  }
  // Debug decomposition only: [native preexisting, gap, deficit, heading,
  // overshoot, cruise]. Values are accumulated separately so score arithmetic
  // order and float rounding stay bit-identical.
  // Stage A diagnostics: record raw clearance minima, preexisting native cost,
  // and sampled forward speed profile per batch.
  struct DiagBatch {
   double native_pre=0.;
   double min_gap_cv=1e9;
   size_t min_cv_track=0;
   size_t min_cv_step=0;
   double min_cv_time=0.;
   double min_gap_held=1e9;
   double min_vx_1s=0.;
   double vx1=0.;
   bool valid=false;
  };
  std::vector<DiagBatch> diags(batches);
  const bool dt_finite=std::isfinite(data.model_dt)&&data.model_dt>0.f;
  const bool vx_tensor_ok=data.state.vx.dimension()==2&&
                          data.state.vx.shape(0)>=batches&&
                          data.state.vx.shape(1)>=steps;
  const size_t vx_end=(dt_finite&&vx_tensor_ok&&steps>=2)
    ? 1+static_cast<size_t>(std::min(static_cast<double>(steps-1),std::ceil(1./static_cast<double>(data.model_dt))))
    : 0;
  std::vector<std::array<double,6>> terms(batches);
  for(size_t b=0;b<batches;++b){
   double maximum=0.,sum=0.;size_t count=0;
   double b_min_gap_cv=1e9,b_min_gap_held=1e9;
   size_t b_min_cv_track=0,b_min_cv_step=0;
   double b_min_cv_time=0.;
   bool b_gaps_valid=!tracks.empty();
   for(size_t i=0;i<steps;i+=2){
    const double x=data.trajectories.x(b,i),y=data.trajectories.y(b,i),yaw=data.trajectories.yaws(b,i);
    if(!std::isfinite(x)||!std::isfinite(y)||!std::isfinite(yaw))b_gaps_valid=false;
    double cost=0.;
    for(size_t pi=0;pi<tracks.size();++pi){
     const auto & p=tracks[pi];
     const double t_step=age+(i+1)*data.model_dt;
     if(!std::isfinite(t_step))b_gaps_valid=false;
     const double gap=adam_corridor_controller::predictedGap(x,y,yaw,p[0],p[1],p[2],p[3],t_step,radius_);
     cost=std::max(cost,adam_corridor_controller::predictivePenalty(gap,preferred_,critical_));
     if(!std::isfinite(gap))b_gaps_valid=false;
     if(gap<b_min_gap_cv){b_min_gap_cv=gap;b_min_cv_track=pi;b_min_cv_step=i;b_min_cv_time=t_step;}
     const double held_gap=adam_corridor_controller::predictedGap(x,y,yaw,p[0]+p[2]*age,p[1]+p[3]*age,0.,0.,0.,radius_);
     if(!std::isfinite(held_gap))b_gaps_valid=false;
     if(held_gap<b_min_gap_held)b_min_gap_held=held_gap;
    }
    maximum=std::max(maximum,cost);sum+=cost;++count;
   }
   double side_cost=0.;
   double dbg_deficit=0.,dbg_heading=0.,dbg_overshoot=0.;
   for(size_t pi=0;pi<tracks.size();++pi){
    const auto & p=tracks[pi];
    const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
    // Use the same frozen axis chosen for the lane. Do not let a stopping
    // person's velocity axis jump 90/180 degrees mid-encounter.
    const double cr=preferred_cr[pi],sr=preferred_sr[pi];
    if((cr==0.&&sr==0.)||!preferred_valid[pi])continue;
    if(!adam_corridor_controller::passingCorridor(rx,ry,px,py,p[2],p[3],cr,sr,yaw0,radius_,preferred_committed[pi]))continue;
    // Prefer the side with enough sensed space for the robot footprint.
    // This starts a smooth lateral maneuver before a short-horizon collision
    // becomes unavoidable. Finite preference never overrides wall/collision costs.
    const double side=preferred_sides[pi];
    // Guidance reads the ANCHORED body line: raw lateral jitter must not move
    // the lane under the robot. Physical gap cost and gates stay on the live
    // body above.
    const auto g=adam_corridor_controller::anchoredBody(px,py,cr,sr,preferred_anchor[pi]);
    // Deadline deficit catches MPC postponing the lane; same frozen lane/axis,
    // graded at the step where the body reaches the encounter gap instead of
    // the horizon end, which a slow robot can keep promising forever.
    const size_t dk=deadline[pi];
    const double deficit=adam_corridor_controller::passingObservedDeficit(
      data.trajectories.x(b,dk)-g[0],data.trajectories.y(b,dk)-g[1],
      cr,sr,side,preferred_distances[pi]);
    side_cost+=side_weight_*deficit*deficit;
    dbg_deficit+=side_weight_*deficit*deficit;
    // Guidance uses the OBSERVED body line, like the overshoot term: a noisy
    // lateral velocity forecast must not tilt the pursuit reference. The gap
    // cost still uses the future predicted body position.
    double h=0.,overshoot=0.;size_t hn=0;
    for(size_t i=0;i<steps;i+=2){
     const double ox=data.trajectories.x(b,i)-g[0],oy=data.trajectories.y(b,i)-g[1];
     const double observed_lateral=side*(-sr*ox+cr*oy);
     overshoot=std::max(overshoot,adam_corridor_controller::passingObservedOvershoot(
       ox,oy,cr,sr,side,preferred_distances[pi]));
     h+=adam_corridor_controller::passingHeadingPenalty(data.trajectories.yaws(b,i),std::atan2(sr,cr),
       observed_lateral,side,preferred_distances[pi]);++hn;
    }
    const double heading_cost=heading_weight_*h/std::max<size_t>(hn,1);
    const double overshoot_cost=side_weight_*overshoot*overshoot;
    side_cost+=heading_cost;
    side_cost+=overshoot_cost;
    dbg_heading+=heading_cost;
    dbg_overshoot+=overshoot_cost;
   }
   const double gap_cost=weight_*(maximum+.25*sum/std::max<size_t>(count,1));
   // Finite cruise objective, once per batch: mean of the squared signed
   // deficit over the first second only, skipping the measured column 0. A
   // stop pays 200, still far below the native critical gap (200000+) and
   // CostCritic collision (1e6), so clearance wins.
   const double cruise_cost=cruise_active
     ? adam_corridor_controller::cruiseCost(steps,data.model_dt,[&](size_t i){return data.state.vx(b,i);})
     : 0.;
   bool b_vx_valid=dt_finite&&vx_tensor_ok&&(vx_end>1);
   double b_vx1=0.,b_min_vx_1s=1e9;
   if(b_vx_valid){
    const double v1=data.state.vx(b,1);
    if(std::isfinite(v1)){b_vx1=v1;}else{b_vx_valid=false;}
    for(size_t i=1;i<vx_end;++i){
     const double v=data.state.vx(b,i);
     if(!std::isfinite(v)){b_vx_valid=false;break;}
     if(v<b_min_vx_1s)b_min_vx_1s=v;
    }
   }
   if(!b_vx_valid){b_vx1=0.;b_min_vx_1s=0.;}
   const double native=data.costs(b);
   terms[b]={native,gap_cost,dbg_deficit,dbg_heading,dbg_overshoot,cruise_cost};
   data.costs(b)+=static_cast<float>(side_cost+gap_cost+cruise_cost);
   const bool b_valid=b_vx_valid&&b_gaps_valid&&std::isfinite(native)&&(b_min_gap_cv<1e8)&&(b_min_gap_held<1e8)&&std::isfinite(b_min_gap_cv)&&std::isfinite(b_min_gap_held);
   if(!b_valid){b_min_gap_cv=0.;b_min_gap_held=0.;}
   diags[b]={native,b_min_gap_cv,b_min_cv_track,b_min_cv_step,b_min_cv_time,b_min_gap_held,b_min_vx_1s,b_vx1,b_valid};
  }
  size_t best=0;for(size_t b=1;b<batches;++b)if(data.costs(b)<data.costs(best))best=b;
  const size_t mid=steps/2;
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict best: yaw=%.2f cost=%.2f end=(%.2f,%.2f) mid=(%.2f,%.2f;yaw%.2f) cwz0=%.3f",yaw0,data.costs(best),data.trajectories.x(best,steps-1),data.trajectories.y(best,steps-1),data.trajectories.x(best,mid),data.trajectories.y(best,mid),data.trajectories.yaws(best,mid),data.state.cwz(best,0));
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM terms valid=%d dk=%zu lane=%.2f native=%.2f gap=%.2f def=%.2f head=%.2f over=%.2f cruise=%d/%.2f total=%.2f",
    preferred_valid[0]?1:0,deadline[0],preferred_distances[0],terms[best][0],terms[best][1],terms[best][2],terms[best][3],terms[best][4],
    cruise_active?1:0,terms[best][5],terms[best][0]+terms[best][1]+terms[best][2]+terms[best][3]+terms[best][4]+terms[best][5]);
  size_t n_valid=0,n_invalid=0;
  size_t n_vx1_ge_030=0,n_min1s_ge_030=0;
  size_t n_min1s_ge_030_gapcv_ge_crit=0,n_min1s_ge_030_gapheld_ge_crit=0;
  size_t n_cost_screened_cv=0,n_cost_screened_held=0;
  for(size_t b=0;b<batches;++b){
   const auto & d=diags[b];
   if(!d.valid){++n_invalid;continue;}
   ++n_valid;
   if(d.vx1>=.30)++n_vx1_ge_030;
   if(d.min_vx_1s>=.30){
    ++n_min1s_ge_030;
    if(d.min_gap_cv>=critical_){
     ++n_min1s_ge_030_gapcv_ge_crit;
     if(d.native_pre<1e6)++n_cost_screened_cv;
    }
    if(d.min_gap_held>=critical_){
     ++n_min1s_ge_030_gapheld_ge_crit;
     if(d.native_pre<1e6)++n_cost_screened_held;
    }
   }
  }
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,
    "ADAM diag meta: now=%.3f frame=%s dt=%.3f steps=%zu horizon=%.2f tracks=%zu age=%.3f track0_v=(%.2f,%.2f;spd=%.2f) meas_spd=(%.2f,%.2f,w=%.2f) whole_batch_fail_flag=%d",
    now,costmap_ros_->getGlobalFrameID().c_str(),data.model_dt,steps,steps*data.model_dt,
    tracks.size(),age,tracks[0][2],tracks[0][3],std::hypot(tracks[0][2],tracks[0][3]),
    data.state.speed.linear.x,data.state.speed.linear.y,data.state.speed.angular.z,data.fail_flag?1:0);
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,
    "ADAM diag sampled_chosen: b=%zu valid=%d shape_ok=%d dt_finite=%d native_pre=%.2f vx1=%.2f min_vx_1s=%.2f min_gap_cv=%.3f(pt_min trk=%zu step=%zu t=%.2f) min_gap_held=%.3f(pt_min)",
    best,diags[best].valid?1:0,vx_tensor_ok?1:0,dt_finite?1:0,diags[best].native_pre,diags[best].vx1,diags[best].min_vx_1s,
    diags[best].min_gap_cv,diags[best].min_cv_track,diags[best].min_cv_step,diags[best].min_cv_time,
    diags[best].min_gap_held);
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,
    "ADAM diag counts: batches=%zu valid=%zu invalid=%zu vx1_ge_030=%zu min1s_ge_030=%zu min1s_cv_crit=%zu min1s_held_crit=%zu screened_cv=%zu screened_held=%zu [screen: min1s>=0.30 & gap>=%.2f & native_pre<1e6; cost-screened NOT safe; native collision mask UNKNOWN]",
    batches,n_valid,n_invalid,n_vx1_ge_030,n_min1s_ge_030,
    n_min1s_ge_030_gapcv_ge_crit,n_min1s_ge_030_gapheld_ge_crit,
    n_cost_screened_cv,n_cost_screened_held,critical_);

  // Latch scored Adam observation and log mixed-batch metrics
  try {
   adam_corridor_controller::AdamObservation obs;
   obs.wrapper_seq = mask_accept.accepted ? mask_accept.record.seq : 0;
   obs.sim_time = diag_now;
   obs.owner = owner;
   obs.status = adam_corridor_controller::AdamObservationStatus::SCORED;
   obs.mask_valid = mask_accept.accepted && mask_accept.record.valid;
   obs.track_count = tracks.size();
   obs.multi_track_limited = tracks.size() > 1;

   if (!tracks.empty()) {
    obs.track0.committed = preferred_committed[0];
    obs.track0.matched = preferred_committed[0]; // matched commit active
    obs.track0.valid = preferred_valid[0];
    obs.track0.side = preferred_sides[0];
    obs.track0.distance = preferred_distances[0];
    obs.track0.live_x = tracks[0][0] + tracks[0][2] * age;
    obs.track0.live_y = tracks[0][1] + tracks[0][3] * age;
    obs.track0.anchor = preferred_anchor[0];
   }

   if (obs.mask_valid) {
    auto metrics = adam_corridor_controller::evaluateAdamBatchMetrics(
      mask_accept.record, batches, [&](size_t b) { return data.costs(b); });
    obs.mixed = metrics.mixed;
    obs.collision_wins = metrics.collision_wins;
    obs.n_coll = metrics.n_coll;
    obs.n_free = metrics.n_free;
    obs.min_coll = metrics.min_coll;
    obs.min_free = metrics.min_free;
    obs.gap = metrics.gap;
    obs.best_coll_rank = metrics.best_coll_rank;

    RCLCPP_INFO_THROTTLE(logger_, *clock_, 1000,
     "ADAM mask_eval: seq=%lu accepted=%d mask_valid=%d mixed=%d coll_wins=%d n_coll=%zu n_free=%zu min_coll=%.2f min_free=%.2f gap=%.2f best_coll_rank=%zu trk_cnt=%zu trk0_lim=%d trk0_valid=%d trk0_side=%.0f trk0_dist=%.2f",
     obs.wrapper_seq, mask_accept.accepted ? 1 : 0, obs.mask_valid ? 1 : 0,
     obs.mixed ? 1 : 0, obs.collision_wins ? 1 : 0,
     obs.n_coll, obs.n_free, obs.min_coll, obs.min_free, obs.gap, obs.best_coll_rank,
     obs.track_count, obs.multi_track_limited ? 1 : 0, obs.track0.valid ? 1 : 0,
     obs.track0.side, obs.track0.distance);
   } else {
    RCLCPP_INFO_THROTTLE(logger_, *clock_, 1000,
     "ADAM mask_eval: seq=%lu accepted=%d mask_valid=0 reject_reason=%s mask_reason=%s",
     obs.wrapper_seq, mask_accept.accepted ? 1 : 0, mask_accept.reject_reason,
     mask_accept.accepted ? adam_corridor_controller::maskInvalidReasonToString(mask_accept.record.invalid_reason) : "NOT_ACCEPTED");
   }

   {
    std::lock_guard<std::mutex> lock(adam_corridor_controller::g_diag_sync.mtx);
    adam_corridor_controller::g_diag_sync.last_adam_obs = obs;
    adam_corridor_controller::g_diag_sync.has_adam_obs = true;
   }
  } catch (...) {}
  // Do not override CostCritic's physical collision flag or velocity commands.
 }
private:
 std::vector<adam_corridor_controller::PassingState> commits_;
 double side_weight_=35.,side_distance_=.80;
 double heading_weight_=12.;
 double weight_=20.,preferred_=.70,critical_=.10,radius_=.30,ttl_=.6,stamp_=-1e9;
 double goal_x_=0.,goal_y_=0.,goal_yaw_=0.,last_score_time_=-1e9;bool goal_seen_=false;
 std::mutex mutex_;size_t received_=0;std::vector<std::array<double,5>> tracks_;
 rclcpp::Clock::SharedPtr clock_;rclcpp::Subscription<std_msgs::msg::Float64MultiArray>::SharedPtr subscription_;
};

class CostDiagCritic : public CostCritic {
public:
 void initialize() override {
  CostCritic::initialize();
  auto node = parent_.lock();
  if (node) {
   clock_ = node->get_clock();
  }
  RCLCPP_INFO(logger_, "CostDiagCritic initialized (wrapper around CostCritic)");
 }

 void score(CriticData & data) override {
  const void * owner = static_cast<const void *>(&data);
  size_t batches = 0;
  size_t steps = 0;
  const float * costs_ptr = nullptr;
  const double now = clock_ ? clock_->now().seconds() : 0.0;
  uint64_t my_seq = 0;
  std::vector<float> pre_costs;
  bool precopy_ok = false;
  bool shape_ok = false;

  try {
   if (data.trajectories.x.dimension() == 2 && data.costs.dimension() == 1) {
    batches = data.trajectories.x.shape(0);
    steps = data.trajectories.x.shape(1);
    if (batches > 0 && steps > 0 && data.costs.size() == batches) {
     costs_ptr = &data.costs(0);
     shape_ok = true;
    }
   }

   {
    std::lock_guard<std::mutex> lock(adam_corridor_controller::g_diag_sync.mtx);
    my_seq = ++adam_corridor_controller::g_diag_sync.current_seq;
    adam_corridor_controller::g_diag_sync.current_mask = adam_corridor_controller::NativeMaskRecord();
    adam_corridor_controller::g_diag_sync.current_mask.seq = my_seq;
    adam_corridor_controller::g_diag_sync.current_mask.stamp = now;
    adam_corridor_controller::g_diag_sync.current_mask.owner = owner;
    adam_corridor_controller::g_diag_sync.current_mask.costs_ptr = costs_ptr;
    adam_corridor_controller::g_diag_sync.current_mask.batch_size = batches;
    if (!shape_ok) {
     adam_corridor_controller::g_diag_sync.current_mask.valid = false;
     adam_corridor_controller::g_diag_sync.current_mask.invalid_reason =
       adam_corridor_controller::MaskInvalidReason::DIMENSION_MISMATCH;
    }
   }

   if (shape_ok && costs_ptr) {
    pre_costs.assign(costs_ptr, costs_ptr + batches);
    precopy_ok = true;
   }
  } catch (...) {
   precopy_ok = false;
  }

  // CostCritic::score called EXACTLY ONCE unconditionally
  CostCritic::score(data);

  // Diagnostic classification
  try {
   const float * post_costs_ptr = (data.costs.dimension() == 1 && data.costs.size() == batches && batches > 0)
     ? &data.costs(0) : nullptr;
   const bool post_shape_ok = (data.trajectories.x.dimension() == 2 &&
                               data.trajectories.x.shape(0) == batches &&
                               data.trajectories.x.shape(1) == steps &&
                               post_costs_ptr == costs_ptr);

   adam_corridor_controller::NativeMaskRecord rec;
   rec.seq = my_seq;
   rec.stamp = now;
   rec.owner = owner;
   rec.costs_ptr = post_costs_ptr;
   rec.batch_size = batches;
   rec.consumed = false;

   if (!shape_ok || !post_shape_ok) {
    rec.valid = false;
    rec.invalid_reason = adam_corridor_controller::MaskInvalidReason::DIMENSION_MISMATCH;
   } else if (!precopy_ok) {
    rec.valid = false;
    rec.invalid_reason = adam_corridor_controller::MaskInvalidReason::ALLOCATION_FAILED;
   } else {
    adam_corridor_controller::DiagClassificationParams p;
    p.enabled = enabled_;
    p.cost_power = power_;
    p.weight = weight_;
    p.critical_cost = critical_cost_;
    p.collision_cost = collision_cost_;
    p.trajectory_point_step = trajectory_point_step_;
    p.steps = steps;
    p.batches = batches;
    adam_corridor_controller::computeNativeClassification(
      p, pre_costs.data(), post_costs_ptr, rec);
   }

   try {
    std::lock_guard<std::mutex> lock(adam_corridor_controller::g_diag_sync.mtx);
    adam_corridor_controller::g_diag_sync.current_mask = rec;
   } catch (...) {}
  } catch (const std::exception & e) {
   RCLCPP_WARN_THROTTLE(logger_, *clock_, 1000, "COSTDIAG mask exception: %s", e.what());
   try {
    std::lock_guard<std::mutex> lock(adam_corridor_controller::g_diag_sync.mtx);
    adam_corridor_controller::g_diag_sync.current_mask.valid = false;
    adam_corridor_controller::g_diag_sync.current_mask.invalid_reason = adam_corridor_controller::MaskInvalidReason::PARENT_FAILED;
   } catch (...) {}
  } catch (...) {
   RCLCPP_WARN_THROTTLE(logger_, *clock_, 1000, "COSTDIAG mask unknown exception");
   try {
    std::lock_guard<std::mutex> lock(adam_corridor_controller::g_diag_sync.mtx);
    adam_corridor_controller::g_diag_sync.current_mask.valid = false;
    adam_corridor_controller::g_diag_sync.current_mask.invalid_reason = adam_corridor_controller::MaskInvalidReason::PARENT_FAILED;
   } catch (...) {}
  }

  if (!enabled_ || !data.fail_flag) {
   return;
  }
  try {
   diagnoseFail(data);
  } catch (const std::exception & e) {
   RCLCPP_ERROR(logger_, "COSTDIAG exception: %s", e.what());
  } catch (...) {
   RCLCPP_ERROR(logger_, "COSTDIAG unknown exception");
  }
 }

private:
 void logRaster(const std::string & label, double x, double y, double yaw,
                const std::vector<geometry_msgs::msg::Point> & fp,
                nav2_costmap_2d::Costmap2D * costmap) {
  if (fp.empty() || !costmap) return;
  std::vector<std::pair<double, double>> poly;
  poly.reserve(fp.size());
  double min_x = 1e9, max_x = -1e9, min_y = 1e9, max_y = -1e9;
  const double c = std::cos(yaw), s = std::sin(yaw);
  for (const auto & pt : fp) {
   double tx = x + c * pt.x - s * pt.y;
   double ty = y + s * pt.x + c * pt.y;
   poly.push_back({tx, ty});
   min_x = std::min(min_x, tx);
   max_x = std::max(max_x, tx);
   min_y = std::min(min_y, ty);
   max_y = std::max(max_y, ty);
  }

  int raw_min_mx = static_cast<int>(std::floor((min_x - origin_x_) / resolution_)) - 1;
  int raw_max_mx = static_cast<int>(std::floor((max_x - origin_x_) / resolution_)) + 1;
  int raw_min_my = static_cast<int>(std::floor((min_y - origin_y_) / resolution_)) - 1;
  int raw_max_my = static_cast<int>(std::floor((max_y - origin_y_) / resolution_)) + 1;

  int win_min_mx = std::max(0, raw_min_mx);
  int win_max_mx = std::min(static_cast<int>(size_x_ - 1), raw_max_mx);
  int win_min_my = std::max(0, raw_min_my);
  int win_max_my = std::min(static_cast<int>(size_y_ - 1), raw_max_my);

  int span_x = (win_max_mx >= win_min_mx) ? (win_max_mx - win_min_mx + 1) : 0;
  int span_y = (win_max_my >= win_min_my) ? (win_max_my - win_min_my + 1) : 0;

  bool clipped = false;
  if (raw_min_mx < 0 || raw_max_mx >= static_cast<int>(size_x_) ||
      raw_min_my < 0 || raw_max_my >= static_cast<int>(size_y_)) {
   clipped = true;
  }
  if (span_x > 32) {
   clipped = true;
   win_max_mx = win_min_mx + 31;
   span_x = 32;
  }
  if (span_y > 32) {
   clipped = true;
   win_max_my = win_min_my + 31;
   span_y = 32;
  }

  std::ostringstream poly_ss;
  poly_ss << "[";
  for (size_t i = 0; i < poly.size(); ++i) {
   poly_ss << std::fixed << std::setprecision(3) << "[" << poly[i].first << "," << poly[i].second << "]"
           << (i + 1 < poly.size() ? "," : "");
  }
  poly_ss << "]";

  static const char hex_chars[] = "0123456789abcdef";
  std::string hex_str;
  hex_str.reserve(static_cast<size_t>(span_x * span_y * 2));
  for (int my = win_min_my; my <= win_max_my; ++my) {
   for (int mx = win_min_mx; mx <= win_max_mx; ++mx) {
    unsigned char cost = costmap->getCost(static_cast<unsigned int>(mx), static_cast<unsigned int>(my));
    hex_str.push_back(hex_chars[(cost >> 4) & 0x0F]);
    hex_str.push_back(hex_chars[cost & 0x0F]);
   }
  }

  RCLCPP_INFO(logger_,
   "COSTDIAG RASTER label=%s win=[%d,%d,%d,%d] span=(%d,%d) clipped=%d poly=%s hex=%s",
   label.c_str(), win_min_mx, win_max_mx, win_min_my, win_max_my,
   span_x, span_y, clipped ? 1 : 0, poly_ss.str().c_str(), hex_str.c_str());
 }

 void diagnoseFail(CriticData & data) {
  ++fail_seq_;
  const double now = clock_ ? clock_->now().seconds() : 0.0;
  const size_t batches = data.trajectories.x.shape(0);
  const size_t steps = data.trajectories.x.shape(1);
  const double dt = static_cast<double>(data.model_dt);
  const auto & q = data.state.pose.pose.orientation;
  const double yaw0 = std::atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z));
  const double rx = data.state.pose.pose.position.x;
  const double ry = data.state.pose.pose.position.y;
  const double vx = data.state.speed.linear.x;
  const double vy = data.state.speed.linear.y;
  const double wz = data.state.speed.angular.z;

  const bool rewound = (last_detail_time_ >= 0.0) && adam_corridor_controller::timeRewound(last_detail_time_, now);
  const bool do_detail = rewound || (last_detail_time_ < 0.0) || ((now - last_detail_time_) >= 1.0);

  // Read previous Adam observation under lock; guard against exception
  adam_corridor_controller::AdamObservation prev_adam;
  bool has_prev = false;
  try {
   std::lock_guard<std::mutex> lock(adam_corridor_controller::g_diag_sync.mtx);
   has_prev = adam_corridor_controller::g_diag_sync.has_adam_obs;
   if (has_prev) {
    prev_adam = adam_corridor_controller::g_diag_sync.last_adam_obs;
   }
  } catch (...) {
   has_prev = false;
  }

  const double prev_age = has_prev ? (now - prev_adam.sim_time) : -1.0;
  const bool prev_owner_match = has_prev && (prev_adam.owner == static_cast<const void *>(&data));
  const bool prev_eligible = has_prev && prev_owner_match && (prev_age >= 0.0) && (prev_age < 2.0);

  RCLCPP_WARN(logger_,
   "COSTDIAG FAIL_HEADER seq=%zu now=%.3f frame=%s B=%zu S=%zu dt=%.3f point_step=%u fail_flag=%d speed=(%.2f,%.2f,%.2f) pose=(%.3f,%.3f,yaw=%.3f) detail=%s prev_adam=[has=%d elig=%d match=%d seq=%lu age=%.3f status=%s mask_valid=%d mixed=%d coll_wins=%d gap=%.2f best_rank=%zu]",
   fail_seq_, now, costmap_ros_->getGlobalFrameID().c_str(), batches, steps, dt,
   trajectory_point_step_, data.fail_flag ? 1 : 0,
   vx, vy, wz, rx, ry, yaw0,
   do_detail ? "INCLUDED" : "OMITTED_THROTTLED",
   has_prev ? 1 : 0, prev_eligible ? 1 : 0, prev_owner_match ? 1 : 0,
   prev_adam.wrapper_seq, prev_age,
   adam_corridor_controller::adamObservationStatusToString(prev_adam.status),
   prev_adam.mask_valid ? 1 : 0, prev_adam.mixed ? 1 : 0, prev_adam.collision_wins ? 1 : 0,
   prev_adam.gap, prev_adam.best_coll_rank);

  if (!do_detail) {
   return;
  }
  last_detail_time_ = now;

  auto * costmap = costmap_ros_->getCostmap();
  const double pose_stamp = rclcpp::Time(data.state.pose.header.stamp).seconds();
  const double stamp_delta = now - pose_stamp;
  unsigned int t0_mx = 0, t0_my = 0;
  bool t0_in_map = worldToMapFloat(static_cast<float>(rx), static_cast<float>(ry), t0_mx, t0_my);
  unsigned char t0_cost = t0_in_map ? costmap->getCost(t0_mx, t0_my) : 255;
  const auto & footprint = costmap_ros_->getRobotFootprint();
  double t0_fp_score = collision_checker_.footprintCostAtPose(rx, ry, yaw0, footprint);

  RCLCPP_INFO(logger_,
   "COSTDIAG T0_STATE now=%.3f pose_stamp=%.3f delta=%.4f pose=(%.3f,%.3f,yaw=%.3f) in_map=%d mx=%u my=%u center_cost=%u fp_score=%.1f",
   now, pose_stamp, stamp_delta, rx, ry, yaw0, t0_in_map ? 1 : 0, t0_mx, t0_my,
   static_cast<unsigned int>(t0_cost), t0_fp_score);

  std::ostringstream fp_ss;
  for (size_t i = 0; i < footprint.size(); ++i) {
   fp_ss << "[" << footprint[i].x << "," << footprint[i].y << "]" << (i + 1 < footprint.size() ? "," : "");
  }
  RCLCPP_INFO(logger_,
   "COSTDIAG MAP_META origin=(%.3f,%.3f) res=%.4f size=(%u,%u) footprint=[%s]",
   origin_x_, origin_y_, resolution_, size_x_, size_y_, fp_ss.str().c_str());

  const size_t max_j = trajectory_point_step_ > 0 ? (steps / trajectory_point_step_) : 0;
  size_t n_subset = 0;
  size_t count_oom = 0;
  size_t count_lethal_254 = 0;
  size_t count_unknown_255 = 0;
  size_t count_footprint_other = 0;
  size_t count_no_hit = 0;
  std::vector<size_t> step_hits(steps, 0);

  struct CollideSample {
   size_t batch_idx;
   size_t k;
   double t_future;
   float x, y, yaw;
   bool in_map;
   unsigned int mx, my;
   unsigned char center_cost;
   double fp_score;
   int category;
  };
  std::vector<CollideSample> hit_samples;

  for (size_t b = 0; b < batches; b += 8) {
   ++n_subset;
   bool hit = false;
   for (size_t j = 0; j < max_j; ++j) {
    size_t k = j * trajectory_point_step_;
    float px = data.trajectories.x(b, k);
    float py = data.trajectories.y(b, k);
    float pyaw = data.trajectories.yaws(b, k);
    unsigned int mx = 0, my = 0;
    bool in_map = worldToMapFloat(px, py, mx, my);
    unsigned char center_cost = in_map ? costmap->getCost(mx, my) : 255;

    if (in_map && center_cost == 0) {
     continue;
    }

    bool collided = inCollision(static_cast<float>(center_cost), px, py, pyaw);
    if (collided) {
     hit = true;
     if (k < steps) {
      ++step_hits[k];
     }
     double t_fut = (static_cast<double>(k) + 1.0) * dt;
     double fp_score = -1.0;
     if (consider_footprint_ && (center_cost >= possible_collision_cost_ || possible_collision_cost_ < 1.0f)) {
      fp_score = collision_checker_.footprintCostAtPose(
       static_cast<double>(px), static_cast<double>(py), static_cast<double>(pyaw), footprint);
     }
     int cat = 0;
     if (!in_map) {
      cat = 1;
      ++count_oom;
     } else if (center_cost == 254) {
      cat = 2;
      ++count_lethal_254;
     } else if (center_cost == 255) {
      cat = 3;
      ++count_unknown_255;
     } else {
      cat = 4;
      ++count_footprint_other;
     }
     hit_samples.push_back({b, k, t_fut, px, py, pyaw, in_map, mx, my, center_cost, fp_score, cat});
     break;
    }
   }
   if (!hit) {
    ++count_no_hit;
   }
  }

  RCLCPP_INFO(logger_,
   "COSTDIAG SUBSET_HIST subset_total=%zu oom=%zu lethal_254=%zu unknown_255=%zu fp_other=%zu no_hit=%zu sum=%zu",
   n_subset, count_oom, count_lethal_254, count_unknown_255, count_footprint_other, count_no_hit,
   count_oom + count_lethal_254 + count_unknown_255 + count_footprint_other + count_no_hit);

  size_t total_hits = count_oom + count_lethal_254 + count_unknown_255 + count_footprint_other;
  std::ostringstream th_ss;
  bool first_bin = true;
  for (size_t k = 0; k < steps; ++k) {
   if (step_hits[k] > 0) {
    if (!first_bin) th_ss << ",";
    th_ss << k << ":" << step_hits[k];
    first_bin = false;
   }
  }
  RCLCPP_INFO(logger_,
   "COSTDIAG TIME_HIST hits=%zu bins=[%s]",
   total_hits, th_ss.str().c_str());

  logRaster("T0", rx, ry, yaw0, footprint, costmap);

  std::vector<size_t> rep_indices;
  if (!hit_samples.empty()) {
   rep_indices.push_back(0);
   if (hit_samples.size() > 2) {
    rep_indices.push_back(hit_samples.size() / 2);
   }
   if (hit_samples.size() > 1) {
    rep_indices.push_back(hit_samples.size() - 1);
   }
  }

  for (size_t ri = 0; ri < rep_indices.size(); ++ri) {
   const auto & s = hit_samples[rep_indices[ri]];
   RCLCPP_INFO(logger_,
    "COSTDIAG CANDIDATE rep=%zu b=%zu k=%zu t_fut=%.3f pose=(%.3f,%.3f,yaw=%.3f) in_map=%d mx=%u my=%u center_cost=%u fp_score=%.1f cat=%d",
    ri, s.batch_idx, s.k, s.t_future, s.x, s.y, s.yaw, s.in_map ? 1 : 0,
    s.mx, s.my, static_cast<unsigned int>(s.center_cost), s.fp_score, s.category);
   std::string rep_label = "REP_" + std::to_string(ri);
   logRaster(rep_label, s.x, s.y, s.yaw, footprint, costmap);
  }
 }

 size_t fail_seq_ = 0;
 double last_detail_time_ = -1e9;
 rclcpp::Clock::SharedPtr clock_;
};
}
PLUGINLIB_EXPORT_CLASS(mppi::critics::AdamPredictiveCritic,mppi::critics::CriticFunction)
PLUGINLIB_EXPORT_CLASS(mppi::critics::CostDiagCritic,mppi::critics::CriticFunction)
