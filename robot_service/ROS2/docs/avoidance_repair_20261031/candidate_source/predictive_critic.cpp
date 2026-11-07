#include <chrono>
#include <mutex>
#include <vector>
#include <array>
#include "nav2_mppi_controller/critic_function.hpp"
#include "std_msgs/msg/float64_multi_array.hpp"
#include "pluginlib/class_list_macros.hpp"
#include "adam_corridor_controller/predictive_gap.hpp"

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
  if(!enabled_)return;
  std::vector<std::array<double,5>> tracks;double age;size_t received;
  {std::lock_guard<std::mutex> lock(mutex_);tracks=tracks_;received=received_;age=clock_->now().seconds()-stamp_;}
  if(tracks.empty()||age<-.1||age>ttl_){
   RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict idle: received=%zu tracks=%zu age=%.3f",received,tracks.size(),age);return;
  }
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict active: received=%zu tracks=%zu age=%.3f robot=(%.2f,%.2f) first=(%.2f,%.2f;v%.2f,%.2f) traj0=(%.2f,%.2f)",received,tracks.size(),age,data.state.pose.pose.position.x,data.state.pose.pose.position.y,tracks[0][0],tracks[0][1],tracks[0][2],tracks[0][3],data.trajectories.x(0,0),data.trajectories.y(0,0));
  const size_t batches=data.trajectories.x.shape(0),steps=data.trajectories.x.shape(1);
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
   double cr=0.,sr=0.;
   if(!axis_frame_ready)return std::array<double,2>{cr,sr};
   return adam_corridor_controller::corridorAxis(p[2],p[3],map_yaw);
  };
  // Choose the passing side from sensed free space, not only ego lateral
  // position. The nearest side may lead directly into the corridor wall.
  std::vector<double> preferred_sides,preferred_distances;
  auto * map=costmap_ros_->getCostmap();
  for(const auto & p:tracks){
   const auto axis=corridor_axis(p);double cr=axis[0],sr=axis[1];
   const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
   double side=(-sr*(rx-px)+cr*(ry-py))>=0.?1.:-1.;
   auto side_blocked=[&](double sign,double distance){
    for(double along:{-.30,0.,.30})for(double lateral:{-.28,0.,.28}){
     const double shift=(px-rx)*cr+(py-ry)*sr-1.;
     double x=px-shift*cr+along*cr-sr*(sign*distance+lateral);
     double y=py-shift*sr+along*sr+cr*(sign*distance+lateral);
     unsigned int mx,my;
     if(!map->worldToMap(x,y,mx,my) || map->getCost(mx,my)>=254)return true;
    }
    return false;
   };
   // Do not cross an oncoming person's lane just to save a small amount of
   // inflation cost. Switch away from the already occupied side only when
   // its footprint samples are physically blocked and the other side is free.
   const double occupied_side=side;
   auto lane=adam_corridor_controller::passingLane(side,side_distance_,side_blocked);
   side=lane.side;double selected_distance=lane.distance;
   const double now=clock_->now().seconds();
   commits_.erase(std::remove_if(commits_.begin(),commits_.end(),[&](const Commit & q){return now-q.last>1.;}),commits_.end());
   Commit * matched=nullptr;
   for(auto & q:commits_){
    double dt=now-q.last;
    if(std::abs(q.born-p[4])<.01 && std::hypot(px-q.x-q.vx*dt,py-q.y-q.vy*dt)<.8){matched=&q;break;}
   }
   if(matched && std::abs(matched->cr*cr+matched->sr*sr)>.7){
    side=(matched->cr*cr+matched->sr*sr)>0.?matched->side:-matched->side;selected_distance=matched->distance;
    *matched={p[4],px,py,p[2],p[3],side,now,cr,sr,selected_distance};
   } else if(lane.available && (cr!=0.||sr!=0.) && commits_.size()<24){
    if(matched)*matched={p[4],px,py,p[2],p[3],side,now,cr,sr,selected_distance};
    else commits_.push_back({p[4],px,py,p[2],p[3],side,now,cr,sr,selected_distance});
    RCLCPP_INFO(logger_,"ADAM passing commit: body=(%.2f,%.2f) axis=(%.2f,%.2f) occupied=%.0f selected=%.0f distance=%.2f available=%d",px,py,cr,sr,occupied_side,side,selected_distance,lane.available);
   }
   preferred_sides.push_back(side);preferred_distances.push_back(selected_distance);
  }
  for(size_t b=0;b<batches;++b){
   double maximum=0.,sum=0.;size_t count=0;
   for(size_t i=0;i<steps;i+=2){
    const double x=data.trajectories.x(b,i),y=data.trajectories.y(b,i),yaw=data.trajectories.yaws(b,i);
    double cost=0.;
    for(const auto & p:tracks){
     const double gap=adam_corridor_controller::predictedGap(x,y,yaw,p[0],p[1],p[2],p[3],age+(i+1)*data.model_dt,radius_);
     cost=std::max(cost,adam_corridor_controller::predictivePenalty(gap,preferred_,critical_));
    }
    maximum=std::max(maximum,cost);sum+=cost;++count;
   }
   double side_cost=0.;
   for(size_t pi=0;pi<tracks.size();++pi){
    const auto & p=tracks[pi];
    const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
    // Rectilinear corridor passing axis: do not let a small ego turn or
    // noisy lateral leg velocity flip the selected side of the same person.
    const auto axis=corridor_axis(p);double cr=axis[0],sr=axis[1];
    if(cr==0.&&sr==0.)continue;
    if(!adam_corridor_controller::oncomingCorridor(rx,ry,px,py,p[2],p[3],cr,sr,yaw0,radius_))continue;
    // Prefer the side with enough sensed space for the robot footprint.
    // This starts a smooth lateral maneuver before a short-horizon collision
    // becomes unavoidable. Finite preference never overrides wall/collision costs.
    const double side=preferred_sides[pi];
    const double future=(steps)*data.model_dt;
    const double ex=data.trajectories.x(b,steps-1)-(px+p[2]*future);
    const double ey=data.trajectories.y(b,steps-1)-(py+p[3]*future);
    const double lateral=side*(-sr*ex+cr*ey);
    side_cost+=side_weight_*std::pow(std::max(0.,preferred_distances[pi]-lateral),2);
    side_cost+=heading_weight_*adam_corridor_controller::passingHeadingPenalty(
      data.trajectories.yaws(b,steps-1),std::atan2(sr,cr),lateral);
   }
   data.costs(b)+=static_cast<float>(side_cost+weight_*(maximum+.25*sum/std::max<size_t>(count,1)));
  }
  size_t best=0;for(size_t b=1;b<batches;++b)if(data.costs(b)<data.costs(best))best=b;
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict best: yaw=%.2f cost=%.2f end=(%.2f,%.2f) cwz0=%.3f",yaw0,data.costs(best),data.trajectories.x(best,steps-1),data.trajectories.y(best,steps-1),data.state.cwz(best,0));
  // Do not override CostCritic's physical collision flag or velocity commands.
 }
private:
 struct Commit {double born,x,y,vx,vy,side,last,cr,sr,distance;};
 std::vector<Commit> commits_;
 double side_weight_=35.,side_distance_=.80;
 double heading_weight_=12.;
 double weight_=20.,preferred_=.70,critical_=.10,radius_=.30,ttl_=.6,stamp_=-1e9;
 std::mutex mutex_;size_t received_=0;std::vector<std::array<double,5>> tracks_;
 rclcpp::Clock::SharedPtr clock_;rclcpp::Subscription<std_msgs::msg::Float64MultiArray>::SharedPtr subscription_;
};
}
PLUGINLIB_EXPORT_CLASS(mppi::critics::AdamPredictiveCritic,mppi::critics::CriticFunction)
