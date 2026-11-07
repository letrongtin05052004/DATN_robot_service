#include <gtest/gtest.h>
#include "adam_corridor_controller/predictive_gap.hpp"
using namespace adam_corridor_controller;
TEST(PredictiveGap,MovingPersonIntersectsStraightButNotLateralTrajectory){
 // At t=2 robot reaches x=1, person moving left reaches x=1.
 double collision=predictedGap(1.,0.,0.,2.,0.,-.5,0.,2.);
 double detour=predictedGap(1.,.85,0.,2.,0.,-.5,0.,2.);
 EXPECT_LT(collision,0.);EXPECT_GT(detour,.1);
 EXPECT_GT(predictivePenalty(collision),10000.);EXPECT_LT(predictivePenalty(detour),1.);
}
TEST(PredictiveGap,SamePlaceAtDifferentTimesDoesNotMeanCollision){
 double early=predictedGap(1.,0.,0.,2.,0.,-.5,0.,0.);
 double same_time=predictedGap(1.,0.,0.,2.,0.,-.5,0.,2.);
 EXPECT_GT(early,.1);EXPECT_LT(same_time,0.);
}
TEST(PredictiveGap,RespectsRotatedRectangle){
 EXPECT_NEAR(predictedGap(0,0,0,1,0,0,0,0),.43,1e-6);
 EXPECT_NEAR(predictedGap(0,0,M_PI/2,1,0,0,0,0),.44,1e-6);
}
TEST(PassingHeading,AllowsInitialDetourThenPrefersParallel){
 EXPECT_DOUBLE_EQ(passingHeadingPenalty(.7,0.,.3),0.);
 EXPECT_GT(passingHeadingPenalty(.7,0.,.8),passingHeadingPenalty(0.,0.,.8));
 EXPECT_NEAR(passingHeadingPenalty(-M_PI+.2,M_PI,.8),1.-std::cos(.2),1e-9);
 EXPECT_LT(passingHeadingPenalty(.7,0.,.6),passingHeadingPenalty(.7,0.,.8));
}

TEST(PassingAxis,InvariantToOdometryInitializationYaw){
 for(double angle:{0.,.22,1.1,-2.92}){
  auto a=corridorAxis(.3*std::cos(angle),.3*std::sin(angle),angle);
  EXPECT_NEAR(a[0],-std::cos(angle),1e-8);
  EXPECT_NEAR(a[1],-std::sin(angle),1e-8);
  auto b=corridorAxis(-.3*std::sin(angle),.3*std::cos(angle),angle);
  EXPECT_NEAR(b[0],std::sin(angle),1e-8);
  EXPECT_NEAR(b[1],-std::cos(angle),1e-8);
 }
 auto uncertain=corridorAxis(.3,.3,0.);
 EXPECT_DOUBLE_EQ(uncertain[0],0.);EXPECT_DOUBLE_EQ(uncertain[1],0.);
}

TEST(PassingLane,UsesAvailableNarrowerLaneBeforeCrossingPerson){
 auto lane=passingLane(1.,.8,[](double s,double d){return s>0&&d>.72;});
 EXPECT_TRUE(lane.available);EXPECT_DOUBLE_EQ(lane.side,1.);EXPECT_NEAR(lane.distance,.70,1e-8);
 auto other=passingLane(1.,.8,[](double s,double){return s>0;});
 EXPECT_TRUE(other.available);EXPECT_DOUBLE_EQ(other.side,-1.);
 auto blocked=passingLane(1.,.8,[](double,double){return true;});
 EXPECT_FALSE(blocked.available);EXPECT_DOUBLE_EQ(blocked.side,1.);
}

TEST(PassingGate,CorridorClassificationSurvivesEgoTurn){
 for(double a:{0.,.22,1.1,-2.92}){
  double c=std::cos(a),s=std::sin(a);
  auto axis=corridorAxis(.3*c,.3*s,a);
  for(double turn:{0.,.82,1.13,1.40}){
   EXPECT_TRUE(oncomingCorridor(4*c-.5*s,4*s+.5*c,0,0,.3*c,.3*s,axis[0],axis[1],a+M_PI+turn));
  }
 }
 EXPECT_TRUE(oncomingCorridor(0,.8,.4,0,.3,0,-1,0,M_PI));
 EXPECT_FALSE(oncomingCorridor(0,.8,.7,0,.3,0,-1,0,M_PI));
 EXPECT_TRUE(oncomingCorridor(0,.8,.7,0,.3,0,-1,0,M_PI+.78));
 EXPECT_FALSE(oncomingCorridor(4,.5,0,0,-.3,0,-1,0,M_PI));
 // A same-direction pedestrian behind must not turn ADAM around.
 EXPECT_FALSE(oncomingCorridor(0,0,3,.5,-.3,0,1,0,M_PI));
 EXPECT_FALSE(oncomingCorridor(0,0,-3,.5,.3,0,-1,0,0));
}
