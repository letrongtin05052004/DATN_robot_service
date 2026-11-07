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
  EXPECT_TRUE(layer->isCurrent());EXPECT_GT(master->getCost(x,y),100);EXPECT_LT(master->getCost(x,y),253);EXPECT_EQ(master->getCost(5,5),254);
  master->setCost(x,y,254);layer->updateCosts(*master,0,0,100,100);EXPECT_EQ(master->getCost(x,y),254);
  // Empty current message clears forecasts, never observations.
  send(0.,true);update();EXPECT_TRUE(layer->isCurrent());EXPECT_EQ(master->getCost(x,y),0);EXPECT_EQ(master->getCost(5,5),254);
  send(2.);update();EXPECT_FALSE(layer->isCurrent());EXPECT_EQ(master->getCost(x,y),0);EXPECT_EQ(master->getCost(5,5),254);
  // The current observed body is hard, future-only forecast remains soft.
  auto body_pub=node->create_publisher<nav_msgs::msg::GridCells>("/dynamic_obstacle_bodies",1);body_pub->on_activate();
  nav_msgs::msg::GridCells body;body.header.frame_id="odom";body.header.stamp=node->now();body.cell_width=.8;body.cell_height=.8;
  geometry_msgs::msg::Point center;center.x=.7;center.y=.6;body.cells.push_back(center);
  for(int i=0;i<20;++i){body_pub->publish(body);executor.spin_some();std::this_thread::sleep_for(std::chrono::milliseconds(5));}
  send(0.,true);update();unsigned bx,by;ASSERT_TRUE(master->worldToMap(.7,.6,bx,by));EXPECT_EQ(master->getCost(bx,by),254);EXPECT_EQ(master->getCost(5,5),254);
  body.header.stamp=node->now()-rclcpp::Duration::from_seconds(2.);
  for(int i=0;i<20;++i){body_pub->publish(body);executor.spin_some();std::this_thread::sleep_for(std::chrono::milliseconds(5));}
  update();EXPECT_EQ(master->getCost(bx,by),0);EXPECT_EQ(master->getCost(5,5),254);
  executor.remove_node(node->get_node_base_interface());layer.reset();parent.reset();node.reset();
}

TEST(FootprintMask,InsideEdgeMarginAndInvalid)
{
  struct P{double x,y;};
  std::vector<P> sq{{.27,.26},{.27,-.26},{-.27,-.26},{-.27,.26}};
  using adam_corridor_controller::nearFootprint;
  EXPECT_TRUE(nearFootprint(0.,0.,sq,.05));EXPECT_TRUE(nearFootprint(.30,0.,sq,.05));
  EXPECT_FALSE(nearFootprint(.33,0.,sq,.05));EXPECT_FALSE(nearFootprint(.30,0.,sq,0.));
  EXPECT_FALSE(nearFootprint(0.,0.,std::vector<P>{},.05));EXPECT_FALSE(nearFootprint(0.,0.,std::vector<P>{{0.,0.},{1.,0.}},.05));
  EXPECT_FALSE(nearFootprint(NAN,0.,sq,.05));EXPECT_FALSE(nearFootprint(0.,0.,sq,NAN));EXPECT_FALSE(nearFootprint(0.,0.,sq,-1.));
  auto bad=sq;bad[2].x=NAN;EXPECT_FALSE(nearFootprint(0.,0.,bad,.05));
}

TEST(PredictionLayer,BodyNeverPaintsLethalUnderCurrentFootprint)
{
  if(!rclcpp::ok()){int argc=0;char ** argv=nullptr;rclcpp::init(argc,argv);}
  auto node=std::make_shared<nav2_util::LifecycleNode>("prediction_layer_fp_test","",rclcpp::NodeOptions());
  tf2_ros::Buffer tf(node->get_clock());
  auto parent=std::make_unique<nav2_costmap_2d::LayeredCostmap>("odom",false,false);
  parent->resizeMap(100,100,.05,-2.,-2.);
  // Asymmetric spec proves the yaw transform is applied.
  std::vector<geometry_msgs::msg::Point> spec(4);
  spec[0].x=.5;spec[0].y=.1;spec[1].x=.5;spec[1].y=-.1;spec[2].x=-.5;spec[2].y=-.1;spec[3].x=-.5;spec[3].y=.1;
  parent->setFootprint(spec);
  auto layer=std::make_shared<adam_corridor_controller::PredictionLayer>();
  layer->initialize(parent.get(),"prediction",&tf,node,node->create_callback_group(rclcpp::CallbackGroupType::MutuallyExclusive));
  rclcpp::executors::SingleThreadedExecutor executor;executor.add_node(node->get_node_base_interface());
  auto body_pub=node->create_publisher<nav_msgs::msg::GridCells>("/dynamic_obstacle_bodies",1);body_pub->on_activate();
  nav_msgs::msg::GridCells body;body.header.frame_id="odom";body.cell_width=.8;body.cell_height=.8;
  geometry_msgs::msg::Point c;c.x=.35;c.y=0.;body.cells.push_back(c);
  auto master=parent->getCostmap();
  auto cost=[&](double wx,double wy){unsigned x,y;EXPECT_TRUE(master->worldToMap(wx,wy,x,y));return master->getCost(x,y);};
  auto update=[&](double yaw){
    body.header.stamp=node->now();
    for(int i=0;i<20;++i){body_pub->publish(body);executor.spin_some();std::this_thread::sleep_for(std::chrono::milliseconds(5));}
    double minx=1e9,miny=1e9,maxx=-1e9,maxy=-1e9;master->resetMap(0,0,100,100);
    unsigned px,py;ASSERT_TRUE(master->worldToMap(.12,.02,px,py));master->setCost(px,py,254); // physical cell under footprint
    layer->updateBounds(0.,0.,yaw,&minx,&miny,&maxx,&maxy);layer->updateCosts(*master,0,0,100,100);
  };
  update(0.);
  EXPECT_LT(cost(.30,0.),253);EXPECT_LT(cost(.52,0.),253);   // inside footprint / inside +1 cell margin
  EXPECT_EQ(cost(.62,0.),254);EXPECT_EQ(cost(.35,.30),254);  // disk outside footprint stays lethal
  EXPECT_EQ(cost(.12,.02),254);                             // never clears other layers
  update(M_PI/2);                                            // footprint now along y
  EXPECT_EQ(cost(.30,0.),254);EXPECT_LT(cost(.08,.15),253);EXPECT_EQ(cost(.12,.02),254);
  executor.remove_node(node->get_node_base_interface());layer.reset();parent.reset();node.reset();
}
