#include "adam_corridor_controller/corridor.hpp"
#include "adam_corridor_controller/speed.hpp"
#include <mutex>
#include "nav2_regulated_pure_pursuit_controller/regulated_pure_pursuit_controller.hpp"
#include "nav2_regulated_pure_pursuit_controller/collision_checker.hpp"
#include "sensor_msgs/msg/laser_scan.hpp"
#include "std_msgs/msg/float64_multi_array.hpp"
#include "tf2/utils.hpp"
#include "tf2_geometry_msgs/tf2_geometry_msgs.hpp"
#include "pluginlib/class_list_macros.hpp"

namespace adam_corridor_controller
{
using Base=nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController;
class Controller : public Base
{
public:
  void configure(const rclcpp_lifecycle::LifecycleNode::WeakPtr & parent,
    std::string name,std::shared_ptr<tf2_ros::Buffer> tf,
    std::shared_ptr<nav2_costmap_2d::Costmap2DROS> costmap) override
  {
    Base::configure(parent,name,tf,costmap);
    auto node=parent.lock();clock_=node->get_clock();
    subscription_=node->create_subscription<sensor_msgs::msg::LaserScan>(
      "/scan",rclcpp::SensorDataQoS(),[this](sensor_msgs::msg::LaserScan::SharedPtr msg) {
        std::lock_guard<std::mutex> lock(mutex_);scan_=msg;
      });
    yield_diagnostic_=node->create_publisher<std_msgs::msg::Float64MultiArray>("/corridor_plan_yield",10);
    suspend_until_=0.;last_time_=0.;
    diagnostic_=node->create_publisher<std_msgs::msg::Float64MultiArray>("/corridor_centering",10);
  }

  void cleanup() override
  {
    subscription_.reset();diagnostic_.reset();yield_diagnostic_.reset();
    suspend_until_=0.;last_time_=0.;
    {std::lock_guard<std::mutex> lock(mutex_);scan_.reset();plan_=nav_msgs::msg::Path();}
    Base::cleanup();
  }

  void setPlan(const nav_msgs::msg::Path & path) override
  {
    Base::setPlan(path);std::lock_guard<std::mutex> lock(mutex_);plan_=path;
  }

  geometry_msgs::msg::TwistStamped computeVelocityCommands(
    const geometry_msgs::msg::PoseStamped & pose,const geometry_msgs::msg::Twist & velocity,
    nav2_core::GoalChecker * checker) override
  {
    auto command=Base::computeVelocityCommands(pose,velocity,checker);
    const double time=clock_->now().seconds();
    const double limited=speedCeiling(command.twist.linear.x,command.twist.angular.z,
      time>=last_time_ && time<suspend_until_);
    if(command.twist.linear.x>.03){
      // Preserve RPP's turning radius when reducing its speed.
      command.twist.angular.z*=limited/command.twist.linear.x;
      command.twist.linear.x=limited;
    }
    // Always preserve RPP's heading rotation, goal handling, cancellation and stops.
    if (command.twist.linear.x<.03 || std::abs(command.twist.angular.z)>.45) {return command;}
    const double now=clock_->now().seconds();
    if(now<last_time_){suspend_until_=0.;}
    last_time_=now;
    // Keep following the planner briefly after it requested a departure.
    // Do not alternate between centering and avoidance on each replan.
    if(now<suspend_until_){
      std_msgs::msg::Float64MultiArray diag;diag.data={2.,0.,suspend_until_-now};
      yield_diagnostic_->publish(diag);return command;
    }
    sensor_msgs::msg::LaserScan::SharedPtr scan;nav_msgs::msg::Path plan;
    {std::lock_guard<std::mutex> lock(mutex_);scan=scan_;plan=plan_;}
    if (!scan || plan.poses.size()<3) {return command;}
    geometry_msgs::msg::PoseStamped path_pose=pose;
    if(plan.header.frame_id!=pose.header.frame_id){
      try {
        auto transform=tf_->lookupTransform(plan.header.frame_id,pose.header.frame_id,tf2::TimePointZero);
        tf2::doTransform(pose,path_pose,transform);
      } catch(const tf2::TransformException &){return command;}
    }
    const double age=(clock_->now()-rclcpp::Time(scan->header.stamp)).seconds();
    if (age<0 || age>.35) {return command;}
    const auto & goal=plan.poses.back().pose.position;
    if (std::hypot(goal.x-path_pose.pose.position.x,goal.y-path_pose.pose.position.y)<1.) {return command;}
    size_t nearest=0;double distance=1e9;
    for (size_t i=0;i<plan.poses.size();++i) {
      const auto & p=plan.poses[i].pose.position;
      double d=std::hypot(p.x-path_pose.pose.position.x,p.y-path_pose.pose.position.y);
      if(d<distance){distance=d;nearest=i;}
    }
    // Center only on straight path sections. Turns/intersections stay with RPP.
    double length=0;
    std::vector<Point> section;
    const auto & origin=plan.poses[nearest].pose.position;
    section.push_back({origin.x,origin.y});
    const double robot_yaw=tf2::getYaw(path_pose.pose.orientation);
    for (size_t i=nearest+1;i<plan.poses.size() && length<1.8;++i) {
      const auto & a=plan.poses[i-1].pose.position;const auto & b=plan.poses[i].pose.position;
      double segment=std::hypot(b.x-a.x,b.y-a.y);if(segment<.02){continue;}
      section.push_back({b.x,b.y});
      length+=segment;
    }
    if(section.size()<3 || length<1.){return command;}
    const double dx=section.back().x-section.front().x;
    const double dy=section.back().y-section.front().y;
    const double chord=std::hypot(dx,dy);
    if(chord<1. || std::abs(std::remainder(std::atan2(dy,dx)-robot_yaw,2*M_PI))>.25){return command;}
    for(const auto & p:section){
      // Grid plans contain alternating axial/diagonal segments even on a
      // straight aisle. Test geometric departure, not each grid-edge angle.
      if(std::abs(dx*(p.y-section.front().y)-dy*(p.x-section.front().x))/chord>.10){return command;}
    }
    std::vector<Point> points;
    try {
      auto transform=tf_->lookupTransform(costmap_ros_->getBaseFrameID(),scan->header.frame_id,
        tf2::TimePointZero);
      const double yaw=tf2::getYaw(transform.transform.rotation);
      for(size_t i=0;i<scan->ranges.size();++i){
        const double range=scan->ranges[i];
        if(!std::isfinite(range) || range<scan->range_min || range>scan->range_max){continue;}
        const double angle=scan->angle_min+i*scan->angle_increment+yaw;
        points.push_back({transform.transform.translation.x+range*std::cos(angle),
          transform.transform.translation.y+range*std::sin(angle)});
      }
    } catch(const tf2::TransformException &){return command;}
    const auto corridor=estimate(points);if(!corridor){return command;}
    std::vector<Point> future_path;
    double future_length=0.;
    const double c=std::cos(robot_yaw),s=std::sin(robot_yaw);
    for(size_t i=nearest;i<plan.poses.size() && future_length<3.5;++i){
      const auto & p=plan.poses[i].pose.position;
      const double dx=p.x-path_pose.pose.position.x,dy=p.y-path_pose.pose.position.y;
      future_path.push_back({c*dx+s*dy,-s*dx+c*dy});
      if(i+1<plan.poses.size()){
        const auto & q=plan.poses[i+1].pose.position;
        future_length+=std::hypot(q.x-p.x,q.y-p.y);
      }
    }
    const double departure=planDeparture(future_path,*corridor);
    if(departure>.18){
      suspend_until_=now+2.;
      const double limited=speedCeiling(command.twist.linear.x,command.twist.angular.z,true);
      command.twist.angular.z*=limited/command.twist.linear.x;
      command.twist.linear.x=limited;
      std_msgs::msg::Float64MultiArray diag;diag.data={1.,departure,2.};
      yield_diagnostic_->publish(diag);return command;
    }
    const double target=std::clamp(1.8*corridor->heading+.65*corridor->lateral,-.30,.30);
    // Limit angular acceleration, without bypassing collision checking.
    const double angular=std::clamp(target,velocity.angular.z-.8*control_duration_,
      velocity.angular.z+.8*control_duration_);
    const double linear=speedCeiling(command.twist.linear.x,angular);
    {
      std::unique_lock<nav2_costmap_2d::Costmap2D::mutex_t> lock(*(costmap_->getMutex()));
      if(collision_checker_->isCollisionImminent(pose,linear,angular,1.8)){return command;}
    }
    command.twist.linear.x=linear;command.twist.angular.z=angular;
    std_msgs::msg::Float64MultiArray diag;
    diag.data={corridor->lateral,corridor->heading,corridor->width,angular};
    diagnostic_->publish(diag);
    return command;
  }
private:
  double suspend_until_{0.},last_time_{0.};
  std::mutex mutex_;
  sensor_msgs::msg::LaserScan::SharedPtr scan_;
  nav_msgs::msg::Path plan_;
  rclcpp::Clock::SharedPtr clock_;
  rclcpp::Subscription<sensor_msgs::msg::LaserScan>::SharedPtr subscription_;
  rclcpp::Publisher<std_msgs::msg::Float64MultiArray>::SharedPtr diagnostic_,yield_diagnostic_;
};
}
PLUGINLIB_EXPORT_CLASS(adam_corridor_controller::Controller,nav2_core::Controller)
