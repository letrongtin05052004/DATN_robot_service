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
