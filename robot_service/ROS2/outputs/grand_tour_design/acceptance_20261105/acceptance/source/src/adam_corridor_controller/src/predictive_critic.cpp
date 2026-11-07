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
#include "nav2_mppi_controller/critic_function.hpp"
#include "nav2_mppi_controller/critics/cost_critic.hpp"
#include "nav2_costmap_2d/cost_values.hpp"
#include "std_msgs/msg/float64_multi_array.hpp"
#include "pluginlib/class_list_macros.hpp"
#include "adam_corridor_controller/predictive_gap.hpp"

// STATIC_NATIVE_DIAG_BEGIN
namespace {
struct StaticNativeRow {
 bool known=false,hit=false;
 double vx1=0.,min_first=0.,max_vx=0.,min_tail=0.,mean_vx=0.,first030=-1.;
};
inline bool staticNativeTick(double now,double last){return std::isfinite(now)&&(!std::isfinite(last)||now<last||now-last>=1.);}
template<class Pose,class Speed,class Collision>
StaticNativeRow staticNativeSample(size_t steps,size_t stride,double dt,Pose pose,Speed speed,Collision collision){
 StaticNativeRow r;
 if(steps<2||stride==0||steps/stride==0||!std::isfinite(dt)||dt<=0.)return r;
 const size_t window=static_cast<size_t>(std::min(double(steps-1),std::ceil(1./dt)));
 const size_t tail=std::max<size_t>(1,steps-window);
 r.min_first=r.max_vx=speed(1);r.min_tail=speed(tail);r.vx1=r.min_first;
 for(size_t i=1;i<steps;++i){
  const double v=speed(i);if(!std::isfinite(v))return StaticNativeRow{};
  r.mean_vx+=v;r.max_vx=std::max(r.max_vx,v);
  if(i<=window)r.min_first=std::min(r.min_first,v);
  if(i>=tail)r.min_tail=std::min(r.min_tail,v);
  if(r.first030<0.&&v>=.30)r.first030=i*dt;
 }
 r.mean_vx/=double(steps-1);
 for(size_t k=0;k<steps;++k){
  const auto p=pose(k);
  if(!std::isfinite(p[0])||!std::isfinite(p[1])||!std::isfinite(p[2]))return StaticNativeRow{};
 }
 for(size_t j=0;j<steps/stride;++j){
  const auto p=pose(j*stride);
  // Preserve native early collision exit after validating geometry.
  if(!r.hit&&collision(p[0],p[1],p[2]))r.hit=true;
 }
 r.known=true;return r;
}
}
// STATIC_NATIVE_DIAG_END

namespace mppi::critics {
class AdamPredictiveCritic : public CriticFunction {
public:
 void initialize() override {
  auto param=parameters_handler_->getParamGetter(name_);
  param(weight_,"cost_weight",20.);param(preferred_,"preferred_clearance",.70);
  param(side_weight_,"passing_side_weight",35.);param(side_distance_,"passing_clearance",.85);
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
  if(!enabled_)return;
  const double now=clock_->now().seconds();
  if(adam_corridor_controller::timeRewound(last_score_time_,now))commits_.clear();
  last_score_time_=now;
  const double gx=data.goal.position.x,gy=data.goal.position.y;
  const auto & gq=data.goal.orientation;
  const double gyaw=std::atan2(2*(gq.w*gq.z+gq.x*gq.y),1-2*(gq.y*gq.y+gq.z*gq.z));
  if(!goal_seen_||adam_corridor_controller::goalChanged(goal_x_,goal_y_,gx,gy,goal_yaw_,gyaw)){
   commits_.clear();
   goal_start_time_=now;
  }
  goal_x_=gx;goal_y_=gy;goal_yaw_=gyaw;goal_seen_=true;

  std::vector<std::array<double,5>> tracks;double age;size_t received;
  {std::lock_guard<std::mutex> lock(mutex_);tracks=tracks_;received=received_;age=now-stamp_;}
  if(tracks.empty()||age<-.1||age>ttl_){
   commits_.clear();last_score_time_=-1e9;
   RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict idle: received=%zu tracks=%zu age=%.3f",received,tracks.size(),age);
   // Static idle cruise (target .55, weight 200 via cruiseCost). Only when the
   // tracker reports an EMPTY scene that is not from the future; stale/future
   // NONEMPTY tracks stay unscored. Age has no upper bound on purpose: static
   // boxes live in the costmap, not the tracker. Every guard fails closed for
   // the WHOLE cycle before any cost is written, so no batch gains a relative
   // advantage from corrupt input. Native collision (1e9) dominates.
   if(!tracks.empty()||!(age>=-.1))return;
   const double dt=data.model_dt;
   if(!(dt>0.)||!std::isfinite(dt))return;
   const auto & vx=data.state.vx;
   const size_t batches=vx.shape(0),steps=vx.shape(1);
   if(batches==0||steps<2||data.costs.size()!=batches)return;
   const auto & tr=data.trajectories;
   if(tr.x.shape(0)!=batches||tr.x.shape(1)!=steps||tr.y.shape(0)!=batches||tr.y.shape(1)!=steps||
      tr.yaws.shape(0)!=batches||tr.yaws.shape(1)!=steps)return;
   // Physical bound: |vx| beyond 2 m/s (vx_max .59) is corruption, not a sample.
   for(const float v:vx)if(!std::isfinite(v)||std::abs(v)>2.f)return;
   const size_t np=data.path.x.size();
   if(np<2||data.path.y.size()!=np)return;
   for(size_t i=0;i<np;++i)if(!std::isfinite(data.path.x(i))||!std::isfinite(data.path.y(i)))return;
   const auto & q=data.state.pose.pose.orientation;
   const double qn=q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w;
   if(!std::isfinite(qn)||std::abs(qn-1.)>1e-2)return;
   const double rx=data.state.pose.pose.position.x,ry=data.state.pose.pose.position.y;
   if(!std::isfinite(rx)||!std::isfinite(ry)||!std::isfinite(gx)||!std::isfinite(gy))return;
   const double yaw=std::atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));
   const size_t pb=std::min<size_t>(np-1,30);  // same chord as the dynamic branch
   const double tx=data.path.x(pb)-data.path.x(0),ty=data.path.y(pb)-data.path.y(0);
   if(!adam_corridor_controller::cruiseActive(true,std::hypot(gx-rx,gy-ry),std::cos(yaw),std::sin(yaw),tx,ty))return;
   std::vector<double> add(batches);
   for(size_t b=0;b<batches;++b){
    add[b]=adam_corridor_controller::cruiseCost(steps,dt,[&](size_t i){return static_cast<double>(vx(b,i));},.55);
    if(!std::isfinite(add[b])||add[b]<0.)return;
   }
   for(size_t b=0;b<batches;++b)data.costs(b)+=static_cast<float>(add[b]);
   const double goal_elapsed=now-goal_start_time_;
   if(goal_elapsed>=0.0&&goal_elapsed<=2.5){
    RCLCPP_INFO(logger_,"ADAM_D2 static_cruise t=%.2f cost0=%.2f",goal_elapsed,add[0]);
   }
   RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM static cruise: batches=%zu cost0=%.2f",batches,add[0]);
   return;
  }
  double path_tx=0.,path_ty=0.;
  if(data.path.x.size()>1){
   double cum=0.;
   size_t target_idx=data.path.x.size()-1;
   for(size_t i=1;i<data.path.x.size();++i){
    cum+=std::hypot(data.path.x(i)-data.path.x(i-1),data.path.y(i)-data.path.y(i-1));
    if(cum>=3.0){target_idx=i;break;}
   }
   path_tx=data.path.x(target_idx)-data.path.x(0);path_ty=data.path.y(target_idx)-data.path.y(0);
  }
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict active: received=%zu tracks=%zu age=%.3f robot=(%.2f,%.2f) first=(%.2f,%.2f;v%.2f,%.2f) traj0=(%.2f,%.2f)",received,tracks.size(),age,data.state.pose.pose.position.x,data.state.pose.pose.position.y,tracks[0][0],tracks[0][1],tracks[0][2],tracks[0][3],data.trajectories.x(0,0),data.trajectories.y(0,0));
  const size_t batches=data.trajectories.x.shape(0),steps=data.trajectories.x.shape(1);
  // Endpoint and deadline indices need a real horizon; a one-step trajectory
  // has no plan to grade.
  if(steps<2)return;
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
  std::array<double,2> route_axis={0.,0.};
  if(axis_frame_ready && (path_tx*path_tx+path_ty*path_ty>1e-6)){
   route_axis=adam_corridor_controller::routeAxis(path_tx,path_ty,map_yaw);
  }
  auto corridor_axis=[&](const std::array<double,5> & p){
   // Both branches need the map frame: the moving axis and the stopped
   // map-cardinal fallback are both expressed relative to map.
   if(!axis_frame_ready)return std::array<double,2>{0.,0.};
   auto axis=adam_corridor_controller::passingAxis(p[2],p[3],map_yaw,path_tx,path_ty);
   if(path_tx*path_tx+path_ty*path_ty>1e-6){
    if(axis[0]*path_tx+axis[1]*path_ty<0.0){
     axis[0]=-axis[0];axis[1]=-axis[1];
    }
   }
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
  commits_.erase(std::remove_if(commits_.begin(),commits_.end(),[&](const adam_corridor_controller::PassingState & q){return !q.valid() || (now-q.last>ttl_);}),commits_.end());
  constexpr double kCruiseCorridorClearance = 0.88;
  auto point_to_path_dist = [&](double px, double py){
   const size_t path_len = data.path.x.size();
   if(path_len < 2) return 0.0;
   size_t closest_idx = 0;
   double min_r_sq = 1e9;
   for(size_t i = 0; i < path_len; ++i){
    const double dx = data.path.x(i) - rx, dy = data.path.y(i) - ry;
    const double d2 = dx * dx + dy * dy;
    if(d2 < min_r_sq){ min_r_sq = d2; closest_idx = i; }
   }
   if(min_r_sq > 2.25) return 0.0;
   double min_dist_sq = 1e9;
   // 1. Entry segment from robot current position (rx, ry) to path point at closest_idx
   {
    const double x1 = rx, y1 = ry;
    const double x2 = data.path.x(closest_idx), y2 = data.path.y(closest_idx);
    const double dx = x2 - x1, dy = y2 - y1;
    const double l2 = dx * dx + dy * dy;
    double d2;
    if(l2 < 1e-12){
     d2 = (px - x1) * (px - x1) + (py - y1) * (py - y1);
    } else {
     const double t = std::clamp(((px - x1) * dx + (py - y1) * dy) / l2, 0.0, 1.0);
     const double qx = x1 + t * dx, qy = y1 + t * dy;
     d2 = (px - qx) * (px - qx) + (py - qy) * (py - qy);
    }
    min_dist_sq = d2;
   }
   // 2. Path segments forward from closest_idx up to 4.0m arc
   double arc = 0.0;
   for(size_t i = closest_idx; i + 1 < path_len; ++i){
    const double x1 = data.path.x(i), y1 = data.path.y(i);
    const double x2 = data.path.x(i + 1), y2 = data.path.y(i + 1);
    const double dx = x2 - x1, dy = y2 - y1;
    const double seg_len = std::hypot(dx, dy);
    const double l2 = dx * dx + dy * dy;
    double d2;
    if(l2 < 1e-12){
     d2 = (px - x1) * (px - x1) + (py - y1) * (py - y1);
    } else {
     const double t = std::clamp(((px - x1) * dx + (py - y1) * dy) / l2, 0.0, 1.0);
     const double qx = x1 + t * dx, qy = y1 + t * dy;
     d2 = (px - qx) * (px - qx) + (py - qy) * (py - qy);
    }
    if(d2 < min_dist_sq) min_dist_sq = d2;
    arc += seg_len;
    if(arc >= 6.0) break;
   }
   return std::sqrt(min_dist_sq);
  };
  auto track_corridor_clear = [&](const auto & p, double clearance_threshold){
   if(data.path.x.size() < 2) return false;
   for(double dt_pred = 0.0; dt_pred <= 2.001; dt_pred += 0.25){
    const double px = p[0] + p[2] * (age + dt_pred);
    const double py = p[1] + p[3] * (age + dt_pred);
    const double d = point_to_path_dist(px, py);
    if(d < clearance_threshold) return false;
   }
   return true;
  };
  for(const auto & p:tracks){
   const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
   const double path_dist = point_to_path_dist(px, py);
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
   const bool is_stopped = std::hypot(p[2], p[3]) < 0.15;
   const double front_ego = cr * (px - rx) + sr * (py - ry);
   const double along_track = cr * p[2] + sr * p[3];
   if(matched && along_track > 0.15 && front_ego > 1.20){
    matched->clear();
    matched = nullptr;
   }
   const double rear_margin = adam_corridor_controller::passingRearMargin(yaw0, cr, sr, radius_, .25, .20);
   if(matched && front_ego < -rear_margin){
    matched->clear();
    matched = nullptr;
   }
   if(matched){
    if(!adam_corridor_controller::commitAxisValid(matched->cr,matched->sr,route_axis[0],route_axis[1])){
     RCLCPP_INFO(logger_,"ADAM commit axis invalid: axis=(%.2f,%.2f) route=(%.2f,%.2f)",
                 matched->cr,matched->sr,route_axis[0],route_axis[1]);
     matched->clear();
     matched=nullptr;
    }
   }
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
   double path_lateral = 0.0;
   if(data.path.x.size() > 1){
    double min_d2 = 1e9;
    size_t best_pi = 0;
    for(size_t i = 0; i < data.path.x.size(); ++i){
     double dx = data.path.x(i) - px, dy = data.path.y(i) - py;
     double d2 = dx*dx + dy*dy;
     if(d2 < min_d2){ min_d2 = d2; best_pi = i; }
    }
    double qx = data.path.x(best_pi), qy = data.path.y(best_pi);
    path_lateral = -sr * (qx - px) + cr * (qy - py);
   }
   double robot_lateral = -sr * (rx - px) + cr * (ry - py);
   double side = adam_corridor_controller::passingSide(robot_lateral, path_lateral);
   const bool axis_ok=(cr!=0.||sr!=0.);
   auto probe=[&](double bx,double by,double sign,double distance){
    auto lookup=[&](double x,double y) -> std::pair<bool,uint8_t>{
     unsigned int mx,my;
     if(!map->worldToMap(x,y,mx,my))return {false,255};
     return {true,static_cast<uint8_t>(map->getCost(mx,my))};
    };
    return adam_corridor_controller::laneProbeBlocked(rx,ry,bx,by,cr,sr,sign,distance,lookup);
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
    // Only a body that is already a valid passing subject on its free axis and
    // within the path or robot corridor conflict envelope may acquire a commit.
    const double lateral_dist = std::abs(-sr * (rx - px) + cr * (py - ry));
    const bool in_conflict = (path_dist < kCruiseCorridorClearance || lateral_dist < kCruiseCorridorClearance);
    if(lane.available && (cr!=0.||sr!=0.) && commits_.size()<24 &&
       (!is_stopped || in_conflict) &&
       adam_corridor_controller::passingCorridor(rx,ry,px,py,p[2],p[3],cr,sr,yaw0,radius_)){
     side=lane.side;selected_distance=lane.distance;valid=true;
     adam_corridor_controller::PassingState entry;
     entry.commit(side,selected_distance,p[4],px,py,p[2],p[3],now,cr,sr,gx,gy,gyaw);
     commits_.push_back(entry);
     RCLCPP_INFO(logger_,"ADAM passing commit: body=(%.2f,%.2f) axis=(%.2f,%.2f) occupied=%.0f selected=%.0f distance=%.2f path_dist=%.2f lat_dist=%.2f",px,py,cr,sr,occupied_side,side,selected_distance,path_dist,lateral_dist);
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
   passing=adam_corridor_controller::passingGuidanceActive(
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
  // Far-start objective needs no passing commit; invalid near-pass stays off.
  bool far_cruise=!passing&&commits_.empty()&&
    std::none_of(preferred_valid.begin(),preferred_valid.end(),[](bool v){return v;});
  for(size_t pi=0;pi<tracks.size()&&far_cruise;++pi){
   const auto & p=tracks[pi];
   const bool existing_far = adam_corridor_controller::conflictBeyondHorizon(rx,ry,path_tx,path_ty,
     p[0]+p[2]*age,p[1]+p[3]*age,p[2],p[3],steps,data.model_dt,preferred_,radius_);
   const bool corridor_clear = track_corridor_clear(p, kCruiseCorridorClearance);
   if(!existing_far && !corridor_clear){
    far_cruise = false;
   }
  }
  const bool cruise_active=adam_corridor_controller::cruiseActive(
    (passing||far_cruise)&&!crossing_veto,std::hypot(gx-rx,gy-ry),std::cos(yaw0),std::sin(yaw0),path_tx,path_ty);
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
    if(!adam_corridor_controller::passingGuidanceActive(rx,ry,px,py,p[2],p[3],cr,sr,yaw0,radius_,preferred_committed[pi]))continue;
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
   // CostCritic collision (~492k with collision_cost 1e9); native/CM remain active.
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
  const double goal_elapsed=now-goal_start_time_;
  if(goal_elapsed>=0.0&&goal_elapsed<=2.5){
   double amcl_x=0.,amcl_y=0.,amcl_yaw=0.;
   try {
    auto t=costmap_ros_->getTfBuffer()->lookupTransform("map","base_footprint",tf2::TimePointZero);
    amcl_x=t.transform.translation.x;amcl_y=t.transform.translation.y;
    auto qm=t.transform.rotation;
    amcl_yaw=std::atan2(2*(qm.w*qm.z+qm.x*qm.y),1-2*(qm.y*qm.y+qm.z*qm.z));
   } catch(...) {}
   std::string plan_str="";
   for(size_t pi=0;pi<std::min<size_t>(5,data.path.x.size());++pi){
    char buf[64];
    snprintf(buf,sizeof(buf),"(%.2f,%.2f) ",data.path.x(pi),data.path.y(pi));
    plan_str+=buf;
   }
   RCLCPP_INFO(logger_,"ADAM_D2 t=%.2f amcl=(%.3f,%.3f,%.3f) rob_odom=(%.3f,%.3f,%.3f) best_b=%zu cwz0=%.3f mid=(%.2f,%.2f) end=(%.2f,%.2f) native=%.2f gap=%.2f def=%.2f head=%.2f over=%.2f cruise=%.2f total=%.2f plan5=[%s]",
     goal_elapsed,amcl_x,amcl_y,amcl_yaw,rx,ry,yaw0,best,
     data.state.cwz(best,0),data.trajectories.x(best,mid),data.trajectories.y(best,mid),
     data.trajectories.x(best,steps-1),data.trajectories.y(best,steps-1),
     terms[best][0],terms[best][1],terms[best][2],terms[best][3],terms[best][4],terms[best][5],data.costs(best),plan_str.c_str());
  }
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict best: yaw=%.2f cost=%.2f end=(%.2f,%.2f) mid=(%.2f,%.2f;yaw%.2f) cwz0=%.3f",yaw0,data.costs(best),data.trajectories.x(best,steps-1),data.trajectories.y(best,steps-1),data.trajectories.x(best,mid),data.trajectories.y(best,mid),data.trajectories.yaws(best,mid),data.state.cwz(best,0));
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM terms valid=%d dk=%zu lane=%.2f native=%.2f gap=%.2f def=%.2f head=%.2f over=%.2f far=%d cruise=%d/%.2f total=%.2f",
    preferred_valid[0]?1:0,deadline[0],preferred_distances[0],terms[best][0],terms[best][1],terms[best][2],terms[best][3],terms[best][4],
    far_cruise?1:0,cruise_active?1:0,terms[best][5],terms[best][0]+terms[best][1]+terms[best][2]+terms[best][3]+terms[best][4]+terms[best][5]);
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
  // Do not override CostCritic's physical collision flag or velocity commands.
 }
private:
 std::vector<adam_corridor_controller::PassingState> commits_;
 double side_weight_=35.,side_distance_=.85;
 double heading_weight_=12.;
 double weight_=20.,preferred_=.70,critical_=.10,radius_=.30,ttl_=.6,stamp_=-1e9;
 double goal_x_=0.,goal_y_=0.,goal_yaw_=0.,last_score_time_=-1e9,goal_start_time_=-1e9;bool goal_seen_=false;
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
  bool tick=false,captured=false;double now=0.;
  std::vector<float> pre;const auto wall_start=std::chrono::steady_clock::now();
  const bool fail_before=data.fail_flag;
  try {
   now=clock_?clock_->now().seconds():std::numeric_limits<double>::quiet_NaN();tick=staticNativeTick(now,last_native_diag_);
   if(tick){last_native_diag_=now;++native_diag_seq_;
    if(data.trajectories.x.dimension()==2&&data.costs.dimension()==1&&data.costs.size()==data.trajectories.x.shape(0)&&data.costs.size()>0){
     pre.assign(data.costs.data(),data.costs.data()+data.costs.size());captured=true;
    }
   }
  }catch(...){captured=false;}
  const auto parent_start=std::chrono::steady_clock::now();
  CostCritic::score(data);
  const auto parent_elapsed=std::chrono::steady_clock::now()-parent_start;
  if(tick){try {
   const bool x_shape=data.trajectories.x.dimension()==2;
   const size_t B=x_shape?data.trajectories.x.shape(0):pre.size(),S=x_shape?data.trajectories.x.shape(1):0;const double dt=data.model_dt;
   bool shape=x_shape&&captured&&enabled_&&data.costs.dimension()==1&&data.costs.size()==B&&pre.size()==B&&
    data.trajectories.y.dimension()==2&&data.trajectories.yaws.dimension()==2&&data.state.vx.dimension()==2&&
    data.trajectories.y.shape(0)==B&&data.trajectories.y.shape(1)==S&&data.trajectories.yaws.shape(0)==B&&data.trajectories.yaws.shape(1)==S&&data.state.vx.shape(0)==B&&data.state.vx.shape(1)==S;
   size_t free=0,coll=0,unknown=0,reach30=0,tail30=0,tail50=0,first30=0,vx130=0;
   std::array<size_t,3> best{B,B,B};std::vector<StaticNativeRow> rows(B);
   // MPPI controller owns costmap mutex across scoring; do not take a nested lock.
   auto * map=collision_checker_.getCostmap();
   if(shape&&map&&std::isfinite(resolution_)&&resolution_>0.f&&size_x_>0&&size_y_>0){
    for(size_t b=0;b<B;++b){
     if(!std::isfinite(pre[b])||!std::isfinite(data.costs(b))||!std::isfinite(data.costs(b)-pre[b]))continue;
     rows[b]=staticNativeSample(S,trajectory_point_step_,dt,
      [&](size_t k){return std::array<float,3>{data.trajectories.x(b,k),data.trajectories.y(b,k),data.trajectories.yaws(b,k)};},
      [&](size_t k){return data.state.vx(b,k);},[&](float x,float y,float yaw){
       unsigned int mx=0,my=0;float cost=255.f;
       if(worldToMapFloat(x,y,mx,my)){cost=static_cast<float>(map->getCost(getIndex(mx,my)));if(cost<1.f)return false;}
       return inCollision(cost,x,y,yaw);
      });
     auto & r=rows[b];if(!r.known)continue;if(r.hit){++coll;continue;}++free;
     vx130+=r.vx1>=.30;reach30+=r.max_vx>=.30;tail30+=r.min_tail>=.30;tail50+=r.min_tail>=.50;first30+=r.min_first>=.30;
     const size_t category=r.min_tail>=.30?1:2;
     for(size_t c:{size_t(0),category})if(best[c]==B||data.costs(b)<data.costs(best[c]))best[c]=b;
    }
   }
   unknown=B-free-coll;
   const size_t window=(S>1&&std::isfinite(dt)&&dt>0.)?static_cast<size_t>(std::min(double(S-1),std::ceil(1./dt))):0;
   RCLCPP_INFO(logger_,"COSTDIAG STATIC_WINDOW first=[1,%zu] tail=[%zu,%zu] horizon=%.3f reason=%s first_ge030_negative=NONE",window,std::max<size_t>(1,S-window),S?S-1:0,S*dt,!enabled_?"native_skipped":shape?"sampled_replay":"capture_or_shape_unknown");
   RCLCPP_INFO(logger_,"COSTDIAG STATIC seq=%zu now=%.3f pose_stamp=%.3f frame=%s B=%zu S=%zu dt=%.3f stride=%u fail=%d/%d measured_vx=%.3f free=%zu coll=%zu UNKNOWN=%zu vx1030=%zu first1s030=%zu reaches030=%zu tail030=%zu tail050=%zu enabled=%d shape=%d map=(%u,%u,%.4f) footprint=%d possible=%.1f tracking_unknown=%d elapsed_ms=%.3f [CostCritic collision-valid sampled points; post-Cost cumulative NOT final optimizer]",
    native_diag_seq_,now,rclcpp::Time(data.state.pose.header.stamp).seconds(),costmap_ros_->getGlobalFrameID().c_str(),B,S,dt,trajectory_point_step_,fail_before?1:0,data.fail_flag?1:0,data.state.speed.linear.x,free,coll,unknown,vx130,first30,reach30,tail30,tail50,enabled_?1:0,shape?1:0,map?map->getSizeInCellsX():0,map?map->getSizeInCellsY():0,map?map->getResolution():0.,consider_footprint_?1:0,possible_collision_cost_,is_tracking_unknown_?1:0,std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-wall_start-parent_elapsed).count());
   for(size_t c=0;c<3;++c){if(best[c]==B){RCLCPP_INFO(logger_,"COSTDIAG STATIC_REP category=%zu NONE",c);continue;}
    const size_t b=best[c];const auto & r=rows[b];RCLCPP_INFO(logger_,"COSTDIAG STATIC_REP category=%zu b=%zu vx1=%.3f min_first1s=%.3f max_vx=%.3f min_last1s=%.3f mean=%.3f first_ge030_s=%.3f pre=%.3f post=%.3f native_delta=%.3f end=(%.3f,%.3f)",c,b,r.vx1,r.min_first,r.max_vx,r.min_tail,r.mean_vx,r.first030,pre[b],data.costs(b),data.costs(b)-pre[b],data.trajectories.x(b,S-1),data.trajectories.y(b,S-1));
   }
  }catch(...){RCLCPP_INFO(logger_,"COSTDIAG STATIC UNKNOWN reason=diagnostic_exception");}}
  if (!enabled_ || !data.fail_flag) return;
  try {diagnoseFail(data);}catch(const std::exception & e){RCLCPP_ERROR(logger_,"COSTDIAG exception: %s",e.what());}catch(...){RCLCPP_ERROR(logger_,"COSTDIAG unknown exception");}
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

  RCLCPP_WARN(logger_,
   "COSTDIAG FAIL_HEADER seq=%zu now=%.3f frame=%s B=%zu S=%zu dt=%.3f point_step=%u fail_flag=%d speed=(%.2f,%.2f,%.2f) pose=(%.3f,%.3f,yaw=%.3f) detail=%s",
   fail_seq_, now, costmap_ros_->getGlobalFrameID().c_str(), batches, steps, dt,
   trajectory_point_step_, data.fail_flag ? 1 : 0,
   vx, vy, wz, rx, ry, yaw0,
   do_detail ? "INCLUDED" : "OMITTED_THROTTLED");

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

 size_t native_diag_seq_=0;
 double last_native_diag_=-std::numeric_limits<double>::infinity();
 size_t fail_seq_ = 0;
 double last_detail_time_ = -1e9;
 rclcpp::Clock::SharedPtr clock_;
};
}
PLUGINLIB_EXPORT_CLASS(mppi::critics::AdamPredictiveCritic,mppi::critics::CriticFunction)
PLUGINLIB_EXPORT_CLASS(mppi::critics::CostDiagCritic,mppi::critics::CriticFunction)
