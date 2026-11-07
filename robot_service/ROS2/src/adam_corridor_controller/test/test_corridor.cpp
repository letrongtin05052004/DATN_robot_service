#include "gtest/gtest.h"
#include "adam_corridor_controller/corridor.hpp"
#include "adam_corridor_controller/speed.hpp"
using namespace adam_corridor_controller;
TEST(SpeedProfile,StraightCruiseAndAbsoluteCeiling){
  EXPECT_DOUBLE_EQ(speedCeiling(.6,0),.6);
  EXPECT_DOUBLE_EQ(speedCeiling(.55,.02),.55);
  EXPECT_DOUBLE_EQ(speedCeiling(.8,0),.6);
}
TEST(SpeedProfile,TurnsAndAvoidance){
  EXPECT_DOUBLE_EQ(speedCeiling(.6,.12),.5);
  EXPECT_NEAR(speedCeiling(.6,.6),std::sqrt(.18),1e-9);
  EXPECT_DOUBLE_EQ(speedCeiling(.6,2.),.3);
  EXPECT_DOUBLE_EQ(speedCeiling(.6,0,true),.5);
}
TEST(SpeedProfile,PreservesSafetyAndStops){
  EXPECT_DOUBLE_EQ(speedCeiling(.08,.1,true),.08);
  EXPECT_DOUBLE_EQ(speedCeiling(0,.35),0);
  EXPECT_DOUBLE_EQ(speedCeiling(-.1,0),-.1);
}
std::vector<Point> hallway(double width,double center,double slope=0) {
  std::vector<Point> p;
  for(int i=0;i<35;++i){double x=-.05+i*.05;p.push_back({x,width/2+center+slope*x});p.push_back({x,-width/2+center+slope*x});}
  return p;
}
TEST(Corridor,CenteredAndOffset){
  for(double width:{1.35,1.92,2.40}){
    auto a=estimate(hallway(width,0));ASSERT_TRUE(a);EXPECT_NEAR(a->lateral,0,1e-9);
    auto b=estimate(hallway(width,.15));ASSERT_TRUE(b);EXPECT_NEAR(b->lateral,.15,1e-9);
  }
}
TEST(Corridor,HeadingSign){auto a=estimate(hallway(1.92,0,.1));ASSERT_TRUE(a);EXPECT_NEAR(a->heading,std::atan(.1),1e-9);}
TEST(Corridor,RejectFrontObstacle){auto p=hallway(1.92,0);p.push_back({1.,.1});EXPECT_FALSE(estimate(p));}
TEST(Corridor,RejectCorner){auto p=hallway(1.92,0);for(auto & a:p){if(a.y>0){a.y+=.3*a.x;}}EXPECT_FALSE(estimate(p));}
TEST(Corridor,RejectSingleWall){auto p=hallway(1.92,0);p.erase(std::remove_if(p.begin(),p.end(),[](auto a){return a.y<0;}),p.end());EXPECT_FALSE(estimate(p));}
TEST(Corridor,RejectShortOrNoisySurface){std::vector<Point> p;for(int i=0;i<20;++i){double x=i*.01;p.push_back({x,1});}EXPECT_FALSE(fit(p));auto a=hallway(1.92,0);for(size_t i=0;i<a.size();++i){a[i].y+=(i%3==0?.2:0);}EXPECT_FALSE(estimate(a));}

TEST(CorridorPlan,CenteredGridNoiseDoesNotSuspend){
  std::vector<Point> p={{.5,.02},{1.,-.03},{2.,.04},{3.4,-.02}};
  EXPECT_LT(planDeparture(p,Corridor{0,0,2.4}),.18);
}
TEST(CorridorPlan,AnticipatesAvoidanceBeyondOldSensorWindow){
  std::vector<Point> p={{.5,0},{1.5,0},{2.4,-.25},{3.2,-.6}};
  EXPECT_NEAR(planDeparture(p,Corridor{0,0,2.4}),.6,1e-9);
}
TEST(CorridorPlan,IgnoresBehindAndBeyondHorizon){
  EXPECT_EQ(planDeparture({{-.5,1},{4.,1},{1.,0}},Corridor{0,0,2.4}),0);
}
TEST(CorridorPlan,RotatedOffsetCenterlineIsNotAnAvoidance){
  const double h=.1,b=.15;
  std::vector<Point> p={{.5,std::tan(h)*.5+b},{2.,std::tan(h)*2.+b}};
  EXPECT_NEAR(planDeparture(p,Corridor{b,h,1.92}),0,1e-9);
}
