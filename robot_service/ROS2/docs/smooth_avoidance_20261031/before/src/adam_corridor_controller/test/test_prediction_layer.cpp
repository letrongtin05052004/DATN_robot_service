#include <gtest/gtest.h>
#include <rclcpp/rclcpp.hpp>
#include <nav2_util/lifecycle_node.hpp>
#include <nav2_costmap_2d/layered_costmap.hpp>
#include <tf2_ros/buffer.h>
#include "../src/prediction_layer.cpp"

TEST(PredictionLayer,ForecastExpiresWithoutErasingPhysicalObstacles)
{
  if(!rclcpp::ok()){int argc=0;char ** argv=nullptr;rclcpp::init(argc,argv);}
  auto node=std::make_shared<nav2_util::LifecycleNode>("prediction_layer_test","",rclcpp::NodeOptions());
  tf2_ros::Buffer tf(node->get_clock());
  auto parent=std::make_unique<nav2_costmap_2d::LayeredCostmap>("odom",false,false);
  parent->resizeMap(100,100,.05,-2.,-2.);
  auto layer=std::make_shared<adam_corridor_controller::PredictionLayer>();
  layer->initialize(parent.get(),"prediction",&tf,node,node->create_callback_group(rclcpp::CallbackGroupType::MutuallyExclusive));
  // Lifecycle publishers must be activated explicitly in this isolated test.
  auto pub=node->create_publisher<nav_msgs::msg::GridCells>("/dynamic_obstacle_predictions",1);pub->on_activate();
  rclcpp::executors::SingleThreadedExecutor executor;executor.add_node(node->get_node_base_interface());
  auto send=[&](double age,bool empty=false){
    nav_msgs::msg::GridCells m;m.header.frame_id="odom";m.header.stamp=node->now()-rclcpp::Duration::from_seconds(age);m.cell_width=.8;m.cell_height=.8;
    if(!empty){geometry_msgs::msg::Point p;p.x=1.;p.y=0.;m.cells.push_back(p);}
    for(int i=0;i<20;++i){pub->publish(m);executor.spin_some();std::this_thread::sleep_for(std::chrono::milliseconds(5));}
  };
  auto master=parent->getCostmap();auto update=[&](){
    double minx=1e9,miny=1e9,maxx=-1e9,maxy=-1e9;
    master->resetMap(0,0,100,100);master->setCost(5,5,254); // Independent physical layer fixture.
    layer->updateBounds(0,0,0,&minx,&miny,&maxx,&maxy);
    layer->updateCosts(*master,0,0,100,100);
  };
  send(0.);update();unsigned x,y;ASSERT_TRUE(master->worldToMap(1.,0.,x,y));
  EXPECT_TRUE(layer->isCurrent());EXPECT_EQ(master->getCost(x,y),254);EXPECT_EQ(master->getCost(5,5),254);
  // Empty current message clears forecasts, never observations.
  send(0.,true);update();EXPECT_TRUE(layer->isCurrent());EXPECT_EQ(master->getCost(x,y),0);EXPECT_EQ(master->getCost(5,5),254);
  send(2.);update();EXPECT_FALSE(layer->isCurrent());EXPECT_EQ(master->getCost(x,y),0);EXPECT_EQ(master->getCost(5,5),254);
  executor.remove_node(node->get_node_base_interface());layer.reset();parent.reset();node.reset();
}
