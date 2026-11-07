#include <algorithm>
#include <cmath>
#include <mutex>
#include <nav2_costmap_2d/layer.hpp>
#include <nav2_costmap_2d/layered_costmap.hpp>
#include <nav2_costmap_2d/cost_values.hpp>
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
    node->get_parameter(name_+".enabled",enabled_);node->get_parameter(name_+".ttl",ttl_);
    rclcpp::SubscriptionOptions options;options.callback_group=callback_group_;
    subscription_=node->create_subscription<nav_msgs::msg::GridCells>(
      "/dynamic_obstacle_predictions",rclcpp::QoS(1),
      [this](nav_msgs::msg::GridCells::SharedPtr msg){
        if(msg->cells.size()>240 || msg->cell_width<.2 || msg->cell_width>1.2)return;
        std::lock_guard<std::mutex> lock(mutex_);cloud_=*msg;
      },options);
    current_=false;
  }
  void reset() override
  {
    std::lock_guard<std::mutex> lock(mutex_);cloud_=nav_msgs::msg::GridCells();current_=true;
  }
  bool isClearable() override{return true;}
  void updateBounds(double rx,double ry,double,double * min_x,double * min_y,double * max_x,double * max_y) override
  {
    robot_x_=rx;robot_y_=ry;points_.clear();
    auto touch=[&](const geometry_msgs::msg::Point & p){
      *min_x=std::min(*min_x,p.x-radius_);*min_y=std::min(*min_y,p.y-radius_);
      *max_x=std::max(*max_x,p.x+radius_);*max_y=std::max(*max_y,p.y+radius_);
    };
    for(const auto & p:previous_)touch(p);
    nav_msgs::msg::GridCells msg;
    {std::lock_guard<std::mutex> lock(mutex_);msg=cloud_;}
    const double age=(clock_->now()-rclcpp::Time(msg.header.stamp)).seconds();
    current_=!enabled_ || (age>=-.1 && age<ttl_ && !msg.header.frame_id.empty());
    if(enabled_ && current_ && !msg.cells.empty()){
      try{
        auto transform=tf_->lookupTransform(layered_costmap_->getGlobalFrameID(),msg.header.frame_id,tf2::TimePointZero);
        radius_=std::clamp(static_cast<double>(msg.cell_width)/2.,.1,.6);
        for(const auto & p:msg.cells){
          if(!std::isfinite(p.x) || !std::isfinite(p.y))continue;
          geometry_msgs::msg::PointStamped input,output;input.header=msg.header;input.point=p;
          tf2::doTransform(input,output,transform);points_.push_back(output.point);
        }
      }catch(const tf2::TransformException &){points_.clear();current_=false;}
    }
    for(const auto & p:points_)touch(p);
    previous_=points_;
  }
  void updateCosts(nav2_costmap_2d::Costmap2D & master,int min_i,int min_j,int max_i,int max_j) override
  {
    for(const auto & p:points_){
      int x0,y0,x1,y1;
      master.worldToMapEnforceBounds(p.x-radius_,p.y-radius_,x0,y0);
      master.worldToMapEnforceBounds(p.x+radius_,p.y+radius_,x1,y1);
      for(int y=std::max(y0,min_j);y<=std::min(y1,max_j-1);++y)
        for(int x=std::max(x0,min_i);x<=std::min(x1,max_i-1);++x){
          double wx,wy;master.mapToWorld(x,y,wx,wy);
          // Keep an escape neighborhood for the current robot pose. This mask
          // affects forecasts only; physical obstacle cells remain untouched.
          if(std::hypot(wx-robot_x_,wy-robot_y_)<.38)continue;
          if(std::hypot(wx-p.x,wy-p.y)<=radius_)master.setCost(x,y,nav2_costmap_2d::LETHAL_OBSTACLE);
        }
    }
  }
private:
  std::mutex mutex_;nav_msgs::msg::GridCells cloud_;
  std::vector<geometry_msgs::msg::Point> points_,previous_;
  double ttl_=.6,radius_=.4,robot_x_=0.,robot_y_=0.;
  rclcpp::Subscription<nav_msgs::msg::GridCells>::SharedPtr subscription_;
};
}
PLUGINLIB_EXPORT_CLASS(adam_corridor_controller::PredictionLayer,nav2_costmap_2d::Layer)
