#include <gtest/gtest.h>
#include "adam_dynamic_obstacles/trajectory.hpp"
using namespace adam_dynamic_obstacles;
TEST(Trajectory,InterpolateHoldAndClamp){
  Trajectory r;r.keys={{0,{1,2,0}},{2,{1,2,0}},{6,{3,2,0}}};r.validate(false,.5);
  EXPECT_DOUBLE_EQ(r.sample(1,false)[0],1);EXPECT_DOUBLE_EQ(r.sample(4,false)[0],2);
  EXPECT_DOUBLE_EQ(r.sample(100,false)[0],3);EXPECT_DOUBLE_EQ(r.sample(-1,false)[0],1);
}
TEST(Trajectory,ClosedLoopContinuous){
  Trajectory r;r.keys={{0,{0,0,0}},{2,{1,0,0}},{4,{0,0,0}}};r.validate(true,.5);
  EXPECT_NEAR(r.sample(4.0001,true)[0],.00005,1e-8);
  EXPECT_NEAR(r.sample(3.9999,true)[0],.00005,1e-8);
}
TEST(Trajectory,RejectTeleportOverspeedAndInvalidTiming){
  Trajectory r;r.keys={{0,{0,0,0}},{1,{1,0,0}}};EXPECT_THROW(r.validate(false,.5),std::invalid_argument);
  EXPECT_THROW(r.validate(true,1),std::invalid_argument);
  r.keys[1].t=0;EXPECT_THROW(r.validate(false,.5),std::invalid_argument);
}
TEST(Trajectory,RejectNonfinite){
  Trajectory r;r.keys={{0,{0,0,0}},{1,{NAN,0,0}}};EXPECT_THROW(r.validate(false,.5),std::invalid_argument);
  EXPECT_THROW(r.sample(NAN,false),std::invalid_argument);
}
