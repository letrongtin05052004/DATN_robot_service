#include <algorithm>
#include <cmath>
#include <mutex>
#include <nav2_costmap_2d/layer.hpp>
#include <nav2_costmap_2d/layered_costmap.hpp>
#include <nav2_costmap_2d/cost_values.hpp>
#include <nav2_costmap_2d/footprint.hpp>
#include "adam_corridor_controller/footprint_mask.hpp"
#include <nav_msgs/msg/grid_cells.hpp>
#include <geometry_msgs/msg/point_stamped.hpp>
#include <tf2_geometry_msgs/tf2_geometry_msgs.hpp>
#include <pluginlib/class_list_macros.hpp>

namespace adam_corridor_controller
{
// A separate, expiring forecast layer. Never insert predictions into /scan or
// the persistent physical observation layer. Empty/expired clouds clear only
// prior forecasts through the next master-grid reset/update cycle.
class PredictionLayer : public nav2_costmap_2d::Layer
{
public:
  void onInitialize() override
  {
    auto node=node_.lock();clock_=node->get_clock();
    declareParameter("enabled",rclcpp::ParameterValue(true));
    declareParameter("ttl",rclcpp::ParameterValue(.6));
    declareParameter("mark_cost",rclcpp::ParameterValue(200));
    node->get_parameter(name_+".mark_cost",mark_cost_);mark_cost_=std::clamp(mark_cost_,1,252);
    node->get_parameter(name_+".enabled",enabled_);node->get_parameter(name_+".ttl",ttl_);
    rclcpp::SubscriptionOptions options;options.callback_group=callback_group_;
    subscription_=node->create_subscription<nav_msgs::msg::GridCells>(
      "/dynamic_obstacle_predictions",rclcpp::QoS(1),
      [this](nav_msgs::msg::GridCells::SharedPtr msg){
        if(msg->cells.size()>240 || msg->cell_width<.2 || msg->cell_width>2.0)return;
        std::lock_guard<std::mutex> lock(mutex_);cloud_=*msg;
      },options);
    body_subscription_=node->create_subscription<nav_msgs::msg::GridCells>(
      "/dynamic_obstacle_bodies",rclcpp::QoS(1),
      [this](nav_msgs::msg::GridCells::SharedPtr msg){
        if(msg->cells.size()>40 || msg->cell_width<.4 || msg->cell_width>.8001)return;
        std::lock_guard<std::mutex> lock(mutex_);bodies_=*msg;
      },options);
    current_=false;
  }
  void reset() override
  {
    std::lock_guard<std::mutex> lock(mutex_);cloud_=nav_msgs::msg::GridCells();bodies_=nav_msgs::msg::GridCells();current_=true;
  }
  bool isClearable() override{return true;}
  void updateBounds(double rx,double ry,double ryaw,double * min_x,double * min_y,double * max_x,double * max_y) override
  {
    robot_x_=rx;robot_y_=ry;points_.clear();body_points_.clear();footprint_.clear();
    // Padded footprint (Costmap2DROS sets the padded spec) at the current pose.
    const auto & spec=layered_costmap_->getFootprint();
    if(spec.size()>=3&&std::isfinite(rx)&&std::isfinite(ry)&&std::isfinite(ryaw))
      nav2_costmap_2d::transformFootprint(rx,ry,ryaw,spec,footprint_);
    auto touch=[&](const geometry_msgs::msg::Point & p){
      *min_x=std::min(*min_x,p.x-std::max(radius_,body_radius_));*min_y=std::min(*min_y,p.y-std::max(radius_,body_radius_));
      *max_x=std::max(*max_x,p.x+std::max(radius_,body_radius_));*max_y=std::max(*max_y,p.y+std::max(radius_,body_radius_));
    };
    for(const auto & p:previous_)touch(p);
    nav_msgs::msg::GridCells msg,body_msg;
    {std::lock_guard<std::mutex> lock(mutex_);msg=cloud_;body_msg=bodies_;}
    const double age=(clock_->now()-rclcpp::Time(msg.header.stamp)).seconds();
    current_=!enabled_ || (age>=-.1 && age<ttl_ && !msg.header.frame_id.empty());
    if(enabled_ && current_ && !msg.cells.empty()){
      try{
        auto transform=tf_->lookupTransform(layered_costmap_->getGlobalFrameID(),msg.header.frame_id,tf2::TimePointZero);
        radius_=std::clamp(static_cast<double>(msg.cell_width)/2.,.1,.9);
        for(const auto & p:msg.cells){
          if(!std::isfinite(p.x) || !std::isfinite(p.y))continue;
          geometry_msgs::msg::PointStamped input,output;input.header=msg.header;input.point=p;
          tf2::doTransform(input,output,transform);points_.push_back(output.point);
        }
      }catch(const tf2::TransformException &){points_.clear();current_=false;}
    }
    const double body_age=(clock_->now()-rclcpp::Time(body_msg.header.stamp)).seconds();
    if(enabled_ && body_age>=-.1 && body_age<ttl_ && !body_msg.cells.empty()){
      try{
        auto transform=tf_->lookupTransform(layered_costmap_->getGlobalFrameID(),body_msg.header.frame_id,tf2::TimePointZero);
        body_radius_=std::clamp(static_cast<double>(body_msg.cell_width)/2.,.2,.4);
        for(const auto & p:body_msg.cells){
          if(!std::isfinite(p.x)||!std::isfinite(p.y))continue;
          geometry_msgs::msg::PointStamped input,output;input.header=body_msg.header;input.point=p;
          tf2::doTransform(input,output,transform);body_points_.push_back(output.point);
        }
      }catch(const tf2::TransformException &){}
    }
    for(const auto & p:points_)touch(p);
    for(const auto & p:body_points_)touch(p);
    previous_=points_;previous_.insert(previous_.end(),body_points_.begin(),body_points_.end());
  }
  void updateCosts(nav2_costmap_2d::Costmap2D & master,int min_i,int min_j,int max_i,int max_j) override
  {
    // Current observed body reconstruction (leg LiDAR under-sees the torso).
    // Future positions below stay soft; this is a bounded current envelope.
    for(const auto & p:body_points_){
      int x0,y0,x1,y1;master.worldToMapEnforceBounds(p.x-body_radius_,p.y-body_radius_,x0,y0);
      master.worldToMapEnforceBounds(p.x+body_radius_,p.y+body_radius_,x1,y1);
      for(int y=std::max(y0,min_j);y<=std::min(y1,max_j-1);++y)
        for(int x=std::max(x0,min_i);x<=std::min(x1,max_i-1);++x){
          double wx,wy;master.mapToWorld(x,y,wx,wy);
          // A body envelope overlapping the robot's CURRENT footprint is a
          // contradiction (contact already happened), not an observation: never
          // paint it there (+1 cell for rasterization). Physical scan cells of
          // other layers are untouched; collision_monitor stays independent.
          if(adam_corridor_controller::nearFootprint(wx,wy,footprint_,master.getResolution()))continue;
          if(std::hypot(wx-p.x,wy-p.y)<=body_radius_)master.setCost(x,y,nav2_costmap_2d::LETHAL_OBSTACLE);
        }
    }
    for(const auto & p:points_){
      int x0,y0,x1,y1;
      master.worldToMapEnforceBounds(p.x-std::max(radius_,body_radius_),p.y-std::max(radius_,body_radius_),x0,y0);
      master.worldToMapEnforceBounds(p.x+std::max(radius_,body_radius_),p.y+std::max(radius_,body_radius_),x1,y1);
      for(int y=std::max(y0,min_j);y<=std::min(y1,max_j-1);++y)
        for(int x=std::max(x0,min_i);x<=std::min(x1,max_i-1);++x){
          double wx,wy;master.mapToWorld(x,y,wx,wy);
          // Keep an escape neighborhood for the current robot pose. This mask
          // affects forecasts only; physical obstacle cells remain untouched.
          if(std::hypot(wx-robot_x_,wy-robot_y_)<.38)continue;
          const double distance=std::hypot(wx-p.x,wy-p.y);
          if(distance<=radius_){
            const auto cost=static_cast<unsigned char>(mark_cost_*(.5+.5*(1.-distance/radius_)));
            // Forecasts advise steering; never downgrade physical lethal cells
            // or turn a possible future position into an impassable wall.
            master.setCost(x,y,std::max(master.getCost(x,y),cost));
          }
        }
    }
  }
private:
  std::mutex mutex_;nav_msgs::msg::GridCells cloud_,bodies_;
  std::vector<geometry_msgs::msg::Point> points_,previous_,body_points_,footprint_;
  int mark_cost_=200;
  double ttl_=.6,radius_=.35,body_radius_=.35,robot_x_=0.,robot_y_=0.;
  rclcpp::Subscription<nav_msgs::msg::GridCells>::SharedPtr subscription_,body_subscription_;
};
}
PLUGINLIB_EXPORT_CLASS(adam_corridor_controller::PredictionLayer,nav2_costmap_2d::Layer)
