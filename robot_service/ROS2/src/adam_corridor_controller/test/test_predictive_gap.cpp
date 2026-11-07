#include <gtest/gtest.h>
#include <limits>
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
TEST(PassingHeading,ArrivalOnLaneIsAlignedForEveryLane){
 // Pure-pursuit reference heading: on the selected lane the desired heading is
 // the axis itself, so zero yaw error pays nothing and +-.1 rad pays exactly 1.
 for(double lane:{.70,.75,.80}){
  for(double side:{1.,-1.}){
   EXPECT_DOUBLE_EQ(passingHeadingPenalty(0.,0.,lane,side,lane),0.);
   EXPECT_NEAR(passingHeadingPenalty(.1,0.,lane,side,lane),1.,1e-12);
   EXPECT_NEAR(passingHeadingPenalty(-.1,0.,lane,side,lane),1.,1e-12);
  }
 }
}

TEST(PassingHeading,InitialLaneDeficitTurnsInEarly){
 const double lane=.80,lateral=.525;
 const double desired=std::atan2(lane-lateral,.80);
 EXPECT_NEAR(desired,.3311,1e-4);
 // Matching the pursuit heading is free; flat yaw ignores the early turn-in.
 EXPECT_DOUBLE_EQ(passingHeadingPenalty(desired,0.,lateral,1.,lane),0.);
 const double flat=passingHeadingPenalty(0.,0.,lateral,1.,lane);
 EXPECT_NEAR(flat,(1.-std::cos(desired))/(1.-std::cos(.10)),1e-12);
 EXPECT_NEAR(flat,10.86,.02);
}

TEST(PassingHeading,OppositeSideMirrorsGuidanceExactly){
 for(double lane:{.70,.75,.80}){
  for(double lateral:{.20,.525,lane,.90}){
   for(double d:{-.4,-.12,0.,.12,.4}){
    EXPECT_NEAR(passingHeadingPenalty(.3+d,.3,lateral,1.,lane),
      passingHeadingPenalty(.3-d,.3,lateral,-1.,lane),1e-12);
   }
  }
 }
}

TEST(PassingHeading,OverrunCountersteersPastLane){
 const double lane=.75,lateral=.90;
 const double desired=std::atan2(lane-lateral,.80);
 EXPECT_LT(desired,0.);
 // Past the lane the desired heading is negative: countersteering beats flat,
 // flat beats steering further past.
 EXPECT_LT(passingHeadingPenalty(-.12,0.,lateral,1.,lane),
   passingHeadingPenalty(0.,0.,lateral,1.,lane));
 EXPECT_LT(passingHeadingPenalty(0.,0.,lateral,1.,lane),
   passingHeadingPenalty(.12,0.,lateral,1.,lane));
}

TEST(PassingHeading,AlignedButYawedOnLanePaysNormalizedAngle){
 const double lane=.80;
 const double ratio=passingHeadingPenalty(.194,0.,lane,1.,lane);
 EXPECT_NEAR(ratio,(1.-std::cos(.194))/(1.-std::cos(.10)),1e-12);
 EXPECT_NEAR(ratio,3.75,.01);
 EXPECT_NEAR(12.*ratio,45.,.10);
}

TEST(PassingHeading,InitialYawErrorMatchesReferenceCone){
 const double lane=.80,lateral=.525;
 const double desired=std::atan2(lane-lateral,.80);
 const double error=.6-desired;
 EXPECT_NEAR(error,.269,1e-4);
 const double ratio=passingHeadingPenalty(.6,0.,lateral,1.,lane);
 EXPECT_NEAR(ratio,(1.-std::cos(error))/(1.-std::cos(.10)),1e-12);
 EXPECT_NEAR(ratio,7.2,.05);
}

TEST(PassingHeading,ReferenceHeadingWrapsStably){
 const double lane=.75,lateral=.90;
 const double desired=std::atan2(lane-lateral,.80);
 for(double d:{-.4,0.,.4}){
  EXPECT_NEAR(passingHeadingPenalty(desired+d,0.,lateral,1.,lane),
    passingHeadingPenalty(desired+d+2.*M_PI,0.,lateral,1.,lane),1e-12);
  EXPECT_NEAR(passingHeadingPenalty(desired+d-2.*M_PI,0.,lateral,1.,lane),
    passingHeadingPenalty(desired+d,0.,lateral,1.,lane),1e-12);
 }
}

TEST(PassingHeading,StoppedAxisForwardAndBackAlignedSamplesPayNothing){
 const double lane=.80;
 const auto forward=passingAxis(0.,0.,0.,1.,0.);
 const double fyaw=std::atan2(forward[1],forward[0]);
 EXPECT_NEAR(fyaw,0.,1e-12);
 EXPECT_DOUBLE_EQ(passingHeadingPenalty(fyaw,fyaw,lane,1.,lane),0.);
 const auto back=passingAxis(0.,0.,0.,-1.,-.2);
 const double byaw=std::atan2(back[1],back[0]);
 EXPECT_NEAR(byaw,M_PI,1e-12);
 EXPECT_NEAR(passingHeadingPenalty(byaw,byaw,lane,1.,lane),0.,1e-12);
}

TEST(PassingOvershoot,InsideAndAtLaneZeroBeyondLaneIsNormalizedExcess){
 EXPECT_DOUBLE_EQ(passingOvershoot(.70,.75),0.);
 EXPECT_DOUBLE_EQ(passingOvershoot(.75,.75),0.);
 EXPECT_NEAR(passingOvershoot(.865,.75),1.15,1e-12);
 EXPECT_NEAR(passingOvershoot(.80,.75),.5,1e-12);
 // Normalized excess in .10m units, not raw distance and not squared.
 EXPECT_NEAR(passingOvershoot(.90,.75),1.5,1e-12);
 // .06m overshoot on a .80 lane is .6 units: 35*.6^2 = 12.6, so the
 // overshoot term rivals PathFollow's ~10 instead of being negligible.
 EXPECT_NEAR(35.*std::pow(passingOvershoot(.86,.80),2),12.6,1e-12);
}

TEST(PassingOvershoot,MaxMidHorizonOvershootSurvivesEndpointReturn){
 // Lane .75: sample dives to .865 mid-horizon and returns to the lane at the
 // endpoint. Endpoint one-sided side cost is zero; horizon max is not.
 const double lane=.75,side_weight=35.;
 const double lateral[]{.70,.865,.80,.75};
 double overshoot=0.;
 for(size_t i=0;i<4;++i)overshoot=std::max(overshoot,passingOvershoot(lateral[i],lane));
 const double endpoint=std::max(0.,lane-lateral[3]);
 // .115m past the lane is 1.15 normalized units: the same physical dive
 // costs 46.2875 instead of .4625, without changing the .10m scale itself.
 EXPECT_NEAR(overshoot,1.15,1e-12);
 EXPECT_DOUBLE_EQ(endpoint,0.);
 const double side_cost=side_weight*overshoot*overshoot;
 EXPECT_GT(side_cost,0.);
 EXPECT_NEAR(side_cost,46.2875,1e-12);
}

TEST(PassingAxis,AcquisitionAxisMustFollowPlannedPathChord){
 // Crossing body walking north vs west path: reject even if ego is mid-turn.
 // The helper has no yaw input, so a diagonal robot heading cannot admit it.
 EXPECT_FALSE(passingAxisAligned(0.,-1.,-1.,0.));
 EXPECT_FALSE(passingAxisAligned(0.,1.,-1.,0.));
 // Oncoming body walking west with small north drift still follows the path.
 EXPECT_TRUE(passingAxisAligned(-1.,0.,-1.,.15));
 EXPECT_TRUE(passingAxisAligned(-1.,0.,-1.,0.));
 // Degenerate path/axis never acquires a preference.
 EXPECT_FALSE(passingAxisAligned(-1.,0.,0.,0.));
 EXPECT_FALSE(passingAxisAligned(0.,0.,-1.,0.));
 // Perpendicular walking admits no acquisition even when the ego yaw points
 // at the body; the uncommitted oncoming gate would otherwise admit it.
 EXPECT_FALSE(passingAxisAligned(0.,-1.,-1.,0.));
}

TEST(PassingOvershoot,ObservedBodyLineIgnoresLateralVelocityForecast){
 // Body at (0,0), axis +x, side +1, lane .75. A sample .115m past the lane is
 // 1.15 normalized units, measured against the observed (age-compensated)
 // body line. Horizon position does not enter, so a noisy lateral velocity
 // cannot amplify the penalty.
 EXPECT_NEAR(passingObservedOvershoot(1.,.865,1.,0.,1.,.75),1.15,1e-12);
 EXPECT_NEAR(passingObservedOvershoot(2.4,.865,1.,0.,1.,.75),1.15,1e-12);
 EXPECT_DOUBLE_EQ(passingObservedOvershoot(1.,.75,1.,0.,1.,.75),0.);
 // Sides mirror: a negative side measures the opposite lateral direction.
 EXPECT_NEAR(passingObservedOvershoot(1.,-.865,1.,0.,-1.,.75),1.15,1e-12);
 // Forecast gap cost still carries the lateral velocity, unchanged.
 EXPECT_GT(predictedGap(0.,0.,0.,3.,0.,0.,.5,2.4),predictedGap(0.,0.,0.,3.,0.,0.,0.,2.4));
}

TEST(PassingOvershoot,ObservedDeficitNormalizesShortfallFromLane){
 // .665 lateral on a .80 lane is .135m short: .54 normalized units, so the
 // squared side term is 10.206 and rivals PathFollow instead of .64.
 const double deficit=passingObservedDeficit(1.,.665,1.,0.,1.,.80);
 EXPECT_NEAR(deficit,.54,1e-12);
 EXPECT_NEAR(35.*std::pow(deficit,2),10.206,1e-12);
 EXPECT_DOUBLE_EQ(passingObservedDeficit(1.,.80,1.,0.,1.,.80),0.);
 EXPECT_DOUBLE_EQ(passingObservedDeficit(1.,.865,1.,0.,1.,.80),0.);
 // Mirrored side measures the opposite lateral direction.
 EXPECT_NEAR(passingObservedDeficit(1.,-.665,1.,0.,-1.,.80),.54,1e-12);
 // Rotated axis frame and along-axis position leave the shortfall invariant.
 for(double a:{0.,.22,1.1,-2.92}){
  const double cr=std::cos(a),sr=std::sin(a);
  for(double along:{.5,2.,4.}){
   EXPECT_NEAR(passingObservedDeficit(along*cr-.665*sr,along*sr+.665*cr,cr,sr,1.,.80),.54,1e-12);
  }
 }
 // Degenerate axis stays finite.
 EXPECT_TRUE(std::isfinite(passingObservedDeficit(0.,0.,0.,0.,1.,.80)));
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

TEST(PassingAxis,StoppedBodyUsesForwardPathTangent){
 auto moving=passingAxis(.3,0.,0.,1.,0.);
 EXPECT_NEAR(moving[0],-1.,1e-9);EXPECT_NEAR(moving[1],0.,1e-9);
 // data.path points toward the goal, so the fallback axis is +tangent.
 auto stopped=passingAxis(0.,0.,0.,1.,0.);
 EXPECT_NEAR(stopped[0],1.,1e-9);EXPECT_NEAR(stopped[1],0.,1e-9);
 auto unknown=passingAxis(0.,0.,0.,0.,0.);
 EXPECT_DOUBLE_EQ(unknown[0],0.);EXPECT_DOUBLE_EQ(unknown[1],0.);
}

TEST(PassingAxis,StoppedChordSnapsToDominantMapCardinal){
 // Curved Home departure yields raw chord (.95,-.32): the stopped fallback
 // must snap to the map corridor cardinal (+x), never freeze the diagonal.
 auto home=passingAxis(0.,0.,0.,.95,-.32);
 EXPECT_NEAR(home[0],1.,1e-9);EXPECT_NEAR(home[1],0.,1e-9);
 // Same physical corridor under a rotated map frame: map +x stays forward.
 for(double a:{0.,.22,1.1,M_PI/2,-2.92,M_PI}){
  auto axis=passingAxis(0.,0.,a,std::cos(a),std::sin(a));
  EXPECT_NEAR(axis[0],std::cos(a),1e-9);
  EXPECT_NEAR(axis[1],std::sin(a),1e-9);
  EXPECT_GT(axis[0]*std::cos(a)+axis[1]*std::sin(a),.99);
  // Map +y corridor rotates with the map frame too.
  auto lateral=passingAxis(0.,0.,a,-std::sin(a),std::cos(a));
  EXPECT_NEAR(lateral[0],-std::sin(a),1e-9);
  EXPECT_NEAR(lateral[1],std::cos(a),1e-9);
 }
 // Forward direction is preserved, including a reversed map tangent.
 auto back=passingAxis(0.,0.,0.,-1.,-.2);
 EXPECT_NEAR(back[0],-1.,1e-9);EXPECT_NEAR(back[1],0.,1e-9);
}

TEST(PassingAxis,AmbiguousOrDegenerateStoppedChordRejects){
 // 1:1 diagonal chord is not within the 2:1 map-axis dominance: no preference.
 auto ambiguous=passingAxis(0.,0.,0.,1.,1.);
 EXPECT_DOUBLE_EQ(ambiguous[0],0.);EXPECT_DOUBLE_EQ(ambiguous[1],0.);
 auto degenerate=passingAxis(0.,0.,0.,0.,0.);
 EXPECT_DOUBLE_EQ(degenerate[0],0.);EXPECT_DOUBLE_EQ(degenerate[1],0.);
}

TEST(PassingOvershoot,SnappedCardinalKeepsStraightLaneOvershootZero){
 // Map +x corridor, snapped axis (1,0): a .75m straight lane sits exactly on
 // the lane at every along-horizon position, so overshoot stays 0.
 for(double along:{.5,1.5,3.}){
  EXPECT_DOUBLE_EQ(passingObservedOvershoot(along,.75,1.,0.,1.,.75),0.);
 }
 // The raw chord (.95,-.32) tilts the measured body line: overshoot grows
 // with along distance and steers the sample off the straight lane.
 const double n=std::hypot(.95,-.32),cr=.95/n,sr=-.32/n;
 for(double along:{.5,1.5,3.}){
  EXPECT_GT(passingObservedOvershoot(along,.75,cr,sr,1.,.75),0.);
 }
 EXPECT_GT(passingObservedOvershoot(3.,.75,cr,sr,1.,.75),
   passingObservedOvershoot(.5,.75,cr,sr,1.,.75));
}

TEST(PassingGate,StoppedBodyAheadPassesButBehindIsRejected){
 // Stopped body axis is the forward path tangent: +x here.
 EXPECT_TRUE(passingCorridor(0,0,.4,0,0,0,1,0,M_PI));
 EXPECT_TRUE(passingCorridor(0,.8,.4,0,0,0,1,0,M_PI));
 EXPECT_FALSE(passingCorridor(0,0,-.4,0,0,0,1,0,M_PI));
 EXPECT_FALSE(passingCorridor(0,0,-3,0,0,0,1,0,0));
 EXPECT_FALSE(passingCorridor(0,0,5.6,0,0,0,1,0,M_PI));
}

TEST(PassingEpisode,GoalChangeAndTimeRewindResetButReplanDoesNot){
 EXPECT_FALSE(goalChanged(1.,2.,1.03,2.04));
 EXPECT_TRUE(goalChanged(1.,2.,1.06,2.));
 EXPECT_TRUE(goalChanged(1.,2.,1.,2.06));
 EXPECT_FALSE(goalChanged(1.,2.,1.,2.,0.));
 EXPECT_FALSE(goalChanged(1.,2.,1.02,2.,.3));
 EXPECT_TRUE(goalChanged(1.,2.,1.02,2.,.5));
 // Same-goal replan only changes path, never the goal or clock.
 EXPECT_FALSE(goalChanged(1.,2.,1.,2.,.2));
 EXPECT_FALSE(timeRewound(10.,10.2));
 EXPECT_FALSE(timeRewound(10.,10.));
 EXPECT_TRUE(timeRewound(10.,9.999));
}

TEST(PassingAxis,TinyVelocityNoiseDoesNotOverridePathTangent){
 auto noisy=passingAxis(.08,-.04,0.,0.,1.);
 EXPECT_NEAR(noisy[0],0.,1e-9);EXPECT_NEAR(noisy[1],1.,1e-9);
 auto reliable=passingAxis(.3,0.,0.,0.,1.);
 EXPECT_NEAR(reliable[0],-1.,1e-9);EXPECT_NEAR(reliable[1],0.,1e-9);
}

TEST(PassingGate,CommittedSubjectStaysValidAcrossSpeedThresholdAndTurn){
 // Committed passing subject must not toggle gates as its speed noise crosses
 // .15 m/s, and the frozen forward axis must ignore ego mid-turn yaw.
 for(double vy:{.14,.16,.10}){
  for(double yaw:{0.,.82,1.40,-2.92}){
   EXPECT_TRUE(passingCorridor(0,0,.4,0,0,vy,1,0,yaw,.30,true));
   EXPECT_FALSE(passingCorridor(0,0,-.4,0,0,vy,1,0,yaw,.30,true));
  }
 }
 // Uncommitted moving oncoming still requires oncoming direction.
 EXPECT_FALSE(passingCorridor(0,0,.4,0,0,.16,1,0,0.,.30,false));
}

TEST(PassingGuidance,CommittedSubjectHoldsGuidanceUntilCleared){
 // Uncommitted mirrors passingCorridor exactly
 EXPECT_TRUE(passingGuidanceActive(0,0,.4,0,0,0,1,0,0.,.30,false));
 EXPECT_FALSE(passingGuidanceActive(0,0,-.4,0,0,0,1,0,0.,.30,false));

 // Committed maintains guidance across front = -0.4, -0.8, -1.0
 // rear_margin for yaw=0, cr=1, sr=0 is 0.27 + 0.30 + 0.25 + 0.20 = 1.02m
 EXPECT_TRUE(passingGuidanceActive(0,0,.4,0,0,0,1,0,0.,.30,true));
 EXPECT_TRUE(passingGuidanceActive(0,0,-.4,0,0,0,1,0,0.,.30,true));
 EXPECT_TRUE(passingGuidanceActive(0,0,-.8,0,0,0,1,0,0.,.30,true));
 EXPECT_TRUE(passingGuidanceActive(0,0,-1.0,0,0,0,1,0,0.,.30,true));
 // Beyond rear_margin (e.g. -1.5m), guidance releases cleanly
 EXPECT_FALSE(passingGuidanceActive(0,0,-1.5,0,0,0,1,0,0.,.30,true));

 // Ego turn expands rear margin: at 45 degrees, rear_extent ~ 0.378m -> rear_margin ~ 1.13m
 const double yaw45 = M_PI / 4.0;
 EXPECT_TRUE(passingGuidanceActive(0,0,-1.05,0,0,0,1,0,yaw45,.30,true));
 EXPECT_FALSE(passingGuidanceActive(0,0,-1.5,0,0,0,1,0,yaw45,.30,true));

 // Westward corridor axis (cr = -1, sr = 0)
 // Robot at x=0, obstacle at x=0.4 -> front = -1*(0.4 - 0) = -0.4 (robot ahead)
 EXPECT_TRUE(passingGuidanceActive(0,0,.4,0,0,0,-1,0,M_PI,.30,true));
 // Robot at x=0, obstacle at x=1.0 -> front = -1*(1.0 - 0) = -1.0 (robot 1m ahead)
 EXPECT_TRUE(passingGuidanceActive(0,0,1.0,0,0,0,-1,0,M_PI,.30,true));
 // Robot at x=0, obstacle at x=1.5 -> front = -1*(1.5 - 0) = -1.5 (robot 1.5m ahead)
 EXPECT_FALSE(passingGuidanceActive(0,0,1.5,0,0,0,-1,0,M_PI,.30,true));
}

TEST(PassingGate,StoppedAheadStaysSubjectThroughEgoTurn){
 // Heading-independent gate: the body stays ahead while ego turns to avoid it.
 // After passing, a negative front must not pull the robot back toward it.
 for(double yaw:{0.,M_PI/2,M_PI,-M_PI/2}){
  EXPECT_TRUE(passingCorridor(0,0,1.,0.,0.,0.,1.,0.,yaw));
  EXPECT_FALSE(passingCorridor(0,0,-1.,0,0,0,1,0,yaw));
 }
 // A lateral body outside the corridor width is not a passing subject.
 EXPECT_FALSE(passingCorridor(0,0,1.,1.5,0,0,1,0,M_PI));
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

TEST(PassingHeading,StoppedAxisPrefersAheadNotPiReversal){
 // Noisy stopped track in map frame: fallback uses +path, not noise axis.
 auto axis=passingAxis(.08,-.04,0.,1.,0.);
 ASSERT_NEAR(axis[0],1.,1e-9);ASSERT_NEAR(axis[1],0.,1e-9);
 const double axis_yaw=std::atan2(axis[1],axis[0]);
 const double ahead=passingHeadingPenalty(axis_yaw,axis_yaw,.8,1.,.8);
 const double backward=passingHeadingPenalty(axis_yaw+M_PI,axis_yaw,.8,1.,.8);
 EXPECT_NEAR(ahead,0.,1e-12);EXPECT_GT(backward,.5);
 EXPECT_LT(ahead,backward);
}

TEST(PassingCommit,CommittedLaneFreeReusesThenBlockedStaysInvalid){
 auto free=[](double,double){return false;};
 auto r=reuseCommit(1.,.8,1.,.8,free);
 EXPECT_TRUE(r.valid);EXPECT_DOUBLE_EQ(r.side,1.);EXPECT_DOUBLE_EQ(r.distance,.8);
 // Committed side blocked: never flip to the free opposite side mid-commit.
 auto alt=reuseCommit(1.,.8,1.,.8,[](double s,double){return s>0.;});
 EXPECT_FALSE(alt.valid);EXPECT_DOUBLE_EQ(alt.side,1.);EXPECT_DOUBLE_EQ(alt.distance,.8);
 // Other side blocked; committed side is free only at the .70 floor.
 auto shallow=reuseCommit(1.,.8,1.,.8,[](double s,double d){return s<0.||d>.725;});
 EXPECT_TRUE(shallow.valid);EXPECT_DOUBLE_EQ(shallow.side,1.);EXPECT_NEAR(shallow.distance,.70,1e-8);
}

TEST(PassingCommit,PrefersShallowerSameSideBeforeCrossingPerson){
 // Committed .80m blocked; .75m on the same side is free and must win over
 // the free lane on the other side of the person.
 auto same=reuseCommit(1.,.8,1.,.8,[](double s,double d){return s>0.&&d>.76;});
 EXPECT_TRUE(same.valid);EXPECT_DOUBLE_EQ(same.side,1.);EXPECT_NEAR(same.distance,.75,1e-8);
}

TEST(PassingCommit,AllLanesBlockedInvalidatesPassingPreference){
 auto none=reuseCommit(1.,.8,1.,.8,[](double,double){return true;});
 EXPECT_FALSE(none.valid);
 auto none_flipped=reuseCommit(1.,.8,-1.,.8,[](double,double){return true;});
 EXPECT_FALSE(none_flipped.valid);
}

TEST(PassingCommit,MatchesSameBornToleranceButNotNeighbouringPerson){
 // Original tight born tolerance; a different confirmation time is not a match.
 EXPECT_FALSE(commitMatches(5.1,1.,2.,0.,0.,100.,5.,1.,2.,0.,0.,100.));
 EXPECT_TRUE(commitMatches(5.,1.01,1.99,.01,0.,100.1,5.,1.,2.,0.,0.,100.));
}

TEST(PassingCommit,AxisFlipExpressesPhysicalSideInChosenFrame){
 // Old axis +x, current chosen axis -x: committed +1 is physical -1.
 auto kept=reuseCommit(1.,.8,-1.,.8,[](double s,double){return s>0.;});
 EXPECT_TRUE(kept.valid);EXPECT_DOUBLE_EQ(kept.side,-1.);EXPECT_DOUBLE_EQ(kept.distance,.8);
 // Physical side blocked in the flipped frame: no opposite-side recovery.
 auto alt=reuseCommit(1.,.8,-1.,.8,[](double s,double){return s<0.;});
 EXPECT_FALSE(alt.valid);EXPECT_DOUBLE_EQ(alt.side,-1.);EXPECT_DOUBLE_EQ(alt.distance,.8);
}

TEST(PassingCommit,OppositeFreeAfterCommitStaysInvalidInEveryFrame){
 for(double dot:{-1.,1.}){
  for(double committed:{1.,-1.}){
   const double kept=dot>0.?committed:-committed;
   // Only the committed physical side is blocked; the opposite is free.
   auto opp=reuseCommit(committed,.8,dot,.8,[&](double s,double){return s==kept;});
   EXPECT_FALSE(opp.valid);
   EXPECT_DOUBLE_EQ(opp.side,kept);EXPECT_DOUBLE_EQ(opp.distance,.8);
  }
 }
}

TEST(PassingCommit,SameBlockedOneCycleThenFreeKeepsPhysicalSide){
 for(double dot:{-1.,1.}){
  const double committed=1.,kept=dot>0.?1.:-1.;
  bool blocked_now=true;
  auto probe=[&](double s,double){return blocked_now||s==-kept;};
  // Transient footprint-probe block: invalid this cycle, commit not flipped.
  auto blocked=reuseCommit(committed,.8,dot,.8,probe);
  EXPECT_FALSE(blocked.valid);
  EXPECT_DOUBLE_EQ(blocked.side,kept);EXPECT_DOUBLE_EQ(blocked.distance,.8);
  // Next cycle the probe clears: same physical side, unchanged lane.
  blocked_now=false;
  auto again=reuseCommit(committed,.8,dot,.8,probe);
  EXPECT_TRUE(again.valid);EXPECT_DOUBLE_EQ(again.side,kept);EXPECT_DOUBLE_EQ(again.distance,.8);
 }
}

TEST(PassingCommit,ShallowerSameSideAllowedButNeverDeepens){
 for(double dot:{-1.,1.}){
  const double committed=1.,kept=dot>0.?1.:-1.;
  // Committed .90 blocked, .85 same physical side free.
  auto up=reuseCommit(committed,.90,dot,.95,[&](double s,double d){return s!=kept||d>.85;});
  EXPECT_TRUE(up.valid);EXPECT_DOUBLE_EQ(up.side,kept);EXPECT_NEAR(up.distance,.85,1e-8);
  // Any preferred above the committed distance cannot deepen the lane.
  for(double preferred:{.95,1.05,1.20}){
   for(double committed_distance:{.70,.75,.80}){
    auto r=reuseCommit(committed,committed_distance,dot,preferred,
      [](double,double){return false;});
    EXPECT_TRUE(r.valid);
    EXPECT_LE(r.distance,committed_distance+1e-9);
    EXPECT_GE(r.distance,.70-1e-9);
   }
  }
 }
}

TEST(PassingCommit,InitialAcquisitionMayStillChooseEitherSide){
 // Acquisition is not a commit: the free opposite side is still allowed.
 auto lane=passingLane(1.,.80,[](double s,double){return s>0.;});
 EXPECT_TRUE(lane.available);EXPECT_DOUBLE_EQ(lane.side,-1.);
 auto narrow=passingLane(-1.,.80,[](double s,double d){return s<0.&&d>.75;});
 EXPECT_TRUE(narrow.available);EXPECT_DOUBLE_EQ(narrow.side,-1.);EXPECT_NEAR(narrow.distance,.75,1e-8);
}

TEST(EncounterDeadline,ChoosesClosingDeadlineNotHorizonEnd){
 // dt=.05, 48 steps = 2.4s horizon. A body 1.27m ahead closing at .6 m/s
 // reaches the .67m gap in 1.0s: step 19, not the endpoint 47.
 EXPECT_EQ(deadlineIndex(1.27,.30,-.30,.05,48),19u);
 // Stopped body would need 2.0s, but the 1.0s cap bounds the early lane
 // checkpoint: step 19, not step 39.
 EXPECT_EQ(deadlineIndex(1.27,.30,.00,.05,48),19u);
 // Far body exceeds the cap too: step 19, not the endpoint 47.
 EXPECT_EQ(deadlineIndex(4.00,.30,-.30,.05,48),19u);
 EXPECT_EQ(deadlineIndex(.40,.30,-.30,.05,48),5u);    // already overlapping: floor
}

TEST(EncounterDeadline,ExplicitFarAndStoppedBodiesHitTheOneSecondCap){
 // Runtime instrument: track 16 was ~2.9-3.3m ahead, closing ~.6 m/s. The
 // .67m gap time exceeded the horizon, so the old clamp put the checkpoint at
 // step 47 and the lane switch started 2.4s away. The fixed 1.0s cap puts it
 // at step 19 while the body is still 2.9m out.
 EXPECT_EQ(deadlineIndex(4.00,.50,-.30,.05,48),19u);
 // An overdue body (gap already closed) still lands on the .30s floor: step 5.
 EXPECT_EQ(deadlineIndex(.40,.50,-.30,.05,48),5u);
}

TEST(EncounterDeadline,ClosingFloorAndRecedingBodyAddNothing){
 // Ego below the .30 m/s floor scores like .30: no excuse to crawl.
 EXPECT_EQ(deadlineIndex(1.27,.05,-.30,.05,48),deadlineIndex(1.27,.30,-.30,.05,48));
 // Reversing ego falls back to the floor, never a negative closing speed.
 EXPECT_EQ(deadlineIndex(1.27,-.40,-.30,.05,48),deadlineIndex(1.27,.30,-.30,.05,48));
 // A receding body (positive along) adds no closing speed.
 EXPECT_EQ(deadlineIndex(1.27,.30,.40,.05,48),deadlineIndex(1.27,.30,.00,.05,48));
 EXPECT_EQ(deadlineIndex(1.27,.30,.40,.05,48),19u);
}

TEST(EncounterDeadline,DegenerateHorizonStaysInBounds){
 EXPECT_EQ(deadlineIndex(1.27,.3,-.3,.05,0),0u);
 EXPECT_EQ(deadlineIndex(1.27,.3,-.3,0.,48),0u);
 EXPECT_EQ(deadlineIndex(1.27,.3,-.3,-.05,48),0u);
 for(std::size_t steps:{1u,2u,3u,5u,48u}){
  const std::size_t ahead=deadlineIndex(9.,.3,-.3,.05,steps);
  const std::size_t behind=deadlineIndex(-9.,.3,-.3,.05,steps);
  EXPECT_LE(ahead,steps-1);EXPECT_LE(behind,steps-1);
 }
 EXPECT_EQ(deadlineIndex(1.27,.3,-.3,.05,1),0u);
 // Horizon shorter than the .30s floor still clamps inside the trajectory.
 EXPECT_EQ(deadlineIndex(1.27,.3,-.3,.01,5),4u);
}

TEST(EncounterDeadline,DeficitAtDeadlineChargesCurrentLateralShortfall){
 // Robot .67 lateral on a .80 lane while the body closes: the endpoint-only
 // read saw .80 and charged nothing, so the robot slowed to .082 instead.
 const std::size_t k=deadlineIndex(1.27,.30,-.30,.05,48);
 ASSERT_EQ(k,19u);
 const double deficit=passingObservedDeficit(1.,.67,1.,0.,1.,.80);
 EXPECT_NEAR(deficit,.52,1e-12);
 EXPECT_NEAR(35.*deficit*deficit,9.464,1e-12);
 EXPECT_DOUBLE_EQ(passingObservedDeficit(1.,.80,1.,0.,1.,.80),0.);
}

TEST(CruiseObjective,ControlledCalibrationTarget40Weight200){
 // Explicit finite objective with the .40 m/s target and weight 200: a .10
 // sample pays 112.5, .30 pays 12.5, .35 pays 3.125, .40+ pays nothing.
 EXPECT_NEAR(cruiseDeficitSq(.1),.5625,1e-12);
 EXPECT_NEAR(200.*cruiseDeficitSq(.1),112.5,1e-9);
 EXPECT_NEAR(200.*cruiseDeficitSq(.3),12.5,1e-9);
 EXPECT_NEAR(200.*cruiseDeficitSq(.35),3.125,1e-12);
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(.4),0.);
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(.5),0.);
 // A stop pays 200, still far below the 200200 critical gap term.
 EXPECT_NEAR(200.*cruiseDeficitSq(0.),200.,1e-12);
 EXPECT_LT(200.*cruiseDeficitSq(0.),20.*predictivePenalty(.09,.5,.10));
 // Mean over samples 0,.40,.40,.40 is 50.
 const double mean=(cruiseDeficitSq(0.)+cruiseDeficitSq(.4)+
   cruiseDeficitSq(.4)+cruiseDeficitSq(.4))/4.;
 EXPECT_NEAR(200.*mean,50.,1e-12);
}

TEST(CruiseVeto,CardinalSnapSharesPassingAxisFrame){
 // Composed exactly as the critic composes it: FORWARD cardinal, never
 // negated (corridorAxis(-.95,-.32,0) == (+1,0)).
 const auto c=corridorAxis(-.95,-.32,0.);
 EXPECT_NEAR(c[0],1.,1e-9);EXPECT_NEAR(c[1],0.,1e-9);
 // Oncoming body on the corridor: along-axis drift is not a crossing.
 EXPECT_FALSE(crossingAhead(0,0,2,0,-.3,.1,c[0],c[1]));
 EXPECT_FALSE(crossingAhead(0,0,2,0,-.3,-.1,c[0],c[1]));
 // Real transverse motion still vetoes.
 EXPECT_TRUE(crossingAhead(0,0,2,0,-.3,.4,c[0],c[1]));
 // Raw curved chord (.8,.6) projects the same motion onto a fake crossing;
 // the snapped cardinal frame does not.
 EXPECT_TRUE(crossingAhead(0,0,1,0,-.3,.1,.8,.6));
 EXPECT_FALSE(crossingAhead(0,0,1,0,-.3,.1,c[0],c[1]));
 // Ambiguous 1:1 chord snaps to a zero axis; crossingAhead yields no vote,
 // so the critic's crossing_veto=true default keeps it fail-closed there.
 const auto ambiguous=corridorAxis(-.7,-.7,0.);
 EXPECT_DOUBLE_EQ(ambiguous[0],0.);EXPECT_DOUBLE_EQ(ambiguous[1],0.);
 EXPECT_FALSE(crossingAhead(0,0,2,0,-.3,.4,ambiguous[0],ambiguous[1]));
}

TEST(CruiseObjective,DeficitSquaredIsSignedAndBounded){
 // Signed vx: reverse is a bigger deficit than standing still, never abs().
 // Intended target is .40 m/s with weight 200.
 EXPECT_NEAR(cruiseDeficitSq(.1),.5625,1e-12);
 EXPECT_NEAR(200.*cruiseDeficitSq(.1),112.5,1e-9);
 EXPECT_NEAR(200.*cruiseDeficitSq(.3),12.5,1e-9);
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(.40),0.);
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(.5),0.);
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(0.),1.);
 // Reversing pays more than stopping but stays finite.
 EXPECT_GT(cruiseDeficitSq(-.5),cruiseDeficitSq(0.));
 EXPECT_TRUE(std::isfinite(200.*cruiseDeficitSq(-.5)));
 EXPECT_GT(200.*cruiseDeficitSq(-.5),200.);
 EXPECT_TRUE(std::isfinite(cruiseDeficitSq(std::nan(""))));
 // Mean of squared deficits, not worst sample: three samples at target.
 const double mean=(cruiseDeficitSq(0.)+cruiseDeficitSq(.40)+cruiseDeficitSq(.40)+cruiseDeficitSq(.40))/4.;
 EXPECT_NEAR(200.*mean,50.,1e-12);
 // A fully stopped candidate stays under the critical physical gap term.
 EXPECT_LT(200.*cruiseDeficitSq(0.),20.*predictivePenalty(.09,.5,.10));
 EXPECT_NEAR(20.*predictivePenalty(.09,.5,.10),200200.,1e-9);
}

TEST(CruiseObjective,GatesPassingGoalDistanceAndPathAlignment){
 // No passing subject: no cruise objective, stopping is allowed.
 EXPECT_FALSE(cruiseActive(false,10.,1.,0.,-1.,0.));
 // Goal within 1.4m: stop at the goal.
 EXPECT_FALSE(cruiseActive(true,1.4,1.,0.,-1.,0.));
 EXPECT_TRUE(cruiseActive(true,1.401,-1.,0.,-1.,0.));
 // Crossing/free-axis body has no path chord.
 EXPECT_FALSE(cruiseActive(true,10.,1.,0.,0.,0.));
 // Startup 90deg heading error and a reversed path chord both stay off.
 EXPECT_FALSE(cruiseActive(true,10.,0.,1.,-1.,0.));
 EXPECT_FALSE(cruiseActive(true,10.,1.,0.,-1.,0.));
 EXPECT_TRUE(cruiseActive(true,10.,-1.,0.,-1.,0.));
 EXPECT_TRUE(cruiseActive(true,10.,-1.,.10,-1.,0.));
 // Non-finite target data never enables the cruise term.
 EXPECT_FALSE(cruiseActive(true,std::nan(""),1.,0.,-1.,0.));
 EXPECT_FALSE(cruiseActive(true,10.,std::nan(""),0.,-1.,0.));
 EXPECT_FALSE(cruiseActive(true,10.,1.,0.,std::nan(""),0.));
}

TEST(CruiseVeto,StoppedBodyIsNotCrossingAndGatedCruiseStaysOff){
 // Stopped body 2m ahead on a +x path chord: no transverse motion, no veto.
 EXPECT_FALSE(crossingAhead(0,0,2,0,0,0,1,0));
 // Same body keeps its committed passing gate (committed ignores velocity)
 // but once it moves across the path at .35 m/s the crossing veto fires.
 EXPECT_TRUE(passingCorridor(0,0,2,0,0,.35,1,0,0.,.30,true));
 EXPECT_TRUE(crossingAhead(0,0,2,0,0,.35,1,0));
 EXPECT_FALSE(passingCorridor(0,0,2,0,0,.35,1,0,0.,.30,true)&&
   !crossingAhead(0,0,2,0,0,.35,1,0));
 // Opposite transverse motion vetoes too: gate is on |lateral velocity|.
 EXPECT_TRUE(crossingAhead(0,0,2,0,0,-.35,1,0));
 // Cruise gate (passing && !veto) still enables when nothing crosses.
 EXPECT_TRUE(cruiseActive(true,10.,-1.,0.,-1.,0.));
 EXPECT_FALSE(cruiseActive(
   passingCorridor(0,0,2,0,0,.35,1,0,0.,.30,true)&&
   !crossingAhead(0,0,2,0,0,.35,1,0),10.,-1.,0.,-1.,0.));
}

TEST(CruiseVeto,IgnoresAlongAxisBehindWideAndDegenerateBodies){
 // Following the path axis (no transverse component) is not a crossing.
 EXPECT_FALSE(crossingAhead(0,0,2,0,-.3,0,1,0));
 // Behind the front -.30m window: a passed body cannot get cruise back.
 EXPECT_FALSE(crossingAhead(0,0,-.4,0,0,.35,1,0));
 // Outside the 1.1m path corridor width.
 EXPECT_FALSE(crossingAhead(0,0,2,1.2,0,.35,1,0));
 // Beyond the 4.5m front window.
 EXPECT_FALSE(crossingAhead(0,0,4.6,0,0,.35,1,0));
 // Zero or non-finite axis has no path frame: no veto.
 EXPECT_FALSE(crossingAhead(0,0,2,0,0,.35,0,0));
 EXPECT_FALSE(crossingAhead(0,0,2,0,0,.35,std::nan(""),0));
 // Non-finite body sample never vetoes (cruiseActive already drops bad gate).
 EXPECT_FALSE(crossingAhead(0,0,2,0,std::nan(""),.35,1,0));
}

TEST(CruiseVeto,AnyTrackVetoesEvenAfterPassingSubjectFound){
 // Scan is OR over ALL tracks, no break after the first passing subject: the
 // oncoming track alone would allow cruise, the second crossing track vetoes.
 const bool passing=passingCorridor(0,0,2,0,-.3,0,1,0,0.,.30,false);
 EXPECT_TRUE(passing);
 bool veto=false;
 veto=crossingAhead(0,0,2,0,-.3,0,1,0)||veto;   // oncoming along axis
 veto=crossingAhead(0,0,2,0,0,.35,1,0)||veto;    // crossing track
 EXPECT_TRUE(veto);
 EXPECT_FALSE(passing&&!veto);
 EXPECT_FALSE(cruiseActive(passing&&!veto,10.,1.,0.,-1.,0.));
}

TEST(CruiseObjective,FirstSecondMeanSkipsMeasuredInitialColumn){
 // vx(b,0) is the measured current speed, identical for every batch: scoring
 // it only adds a constant, so the objective must read columns 1..end-1.
 EXPECT_DOUBLE_EQ(cruiseCost(48,.05,[](std::size_t){return 0.;}),
   cruiseCost(48,.05,[](std::size_t i){return i?0.:-2.;}));
 // Initial column cannot buy a candidate out of a full first-second crawl.
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t i){return i?.40:0.;}),0.,1e-12);
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t i){return i?0.:.40;}),200.,1e-12);
}

TEST(CruiseObjective,FirstSecondMeanGradesEveryIncludedSample){
 // Crawl for the whole first second: full 200, no partial credit.
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t){return 0.;}),200.,1e-12);
 // Fast inside 1.0s and crawling afterwards is free: the window is 1.0s.
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t i){return i<=20?.40:0.;}),0.,1e-12);
 // Crawl inside 1.0s and fast afterwards is not: the future promise is not
 // what stops the robot now.
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t i){return i<=20?0.:.40;}),200.,1e-12);
 // Mean over the window, not a max: half the samples at target halves it.
 double half=0.;
 for(std::size_t i=1;i<=20;++i)half+=cruiseDeficitSq(i%2?0.:.40);
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t i){return i%2?0.:.40;}),200.*half/20.,1e-12);
}

TEST(CruiseObjective,FirstSecondWindowEndsAtSampleTwenty){
 // dt=.05: 1.0s covers columns 1..20. Column 20 is inside, 21 is outside.
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t i){return i==20?0.:.40;}),10.,1e-12);
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t i){return i==21?0.:.40;}),0.,1e-12);
 // Whole horizon crawling: only the first-second samples count.
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t){return 0.;}),200.,1e-12);
}

TEST(CruiseObjective,ShortHorizonUsesAvailableSamples){
 // steps=5, dt=.05: every future column is inside the 1.0s window.
 EXPECT_NEAR(cruiseCost(5,.05,[](std::size_t){return 0.;}),200.,1e-12);
 EXPECT_NEAR(cruiseCost(3,.05,[](std::size_t i){return i==1?0.:.40;}),100.,1e-12);
 EXPECT_NEAR(cruiseCost(2,.05,[](std::size_t){return 0.;}),200.,1e-12);
 EXPECT_NEAR(cruiseCost(2,.05,[](std::size_t){return .40;}),0.,1e-12);
}

TEST(CruiseObjective,DegenerateHorizonOrDtDisablesObjective){
 EXPECT_DOUBLE_EQ(cruiseCost(0,.05,[](std::size_t){return 0.;}),0.);
 EXPECT_DOUBLE_EQ(cruiseCost(1,.05,[](std::size_t){return 0.;}),0.);
 EXPECT_DOUBLE_EQ(cruiseCost(48,0.,[](std::size_t){return 0.;}),0.);
 EXPECT_DOUBLE_EQ(cruiseCost(48,-.05,[](std::size_t){return 0.;}),0.);
 EXPECT_DOUBLE_EQ(cruiseCost(48,std::nan(""),[](std::size_t){return 0.;}),0.);
 EXPECT_DOUBLE_EQ(cruiseCost(48,std::numeric_limits<double>::infinity(),[](std::size_t){return 0.;}),0.);
 // A tiny-but-valid dt must not overflow the 1/dt cast: the horizon caps it.
 EXPECT_NEAR(cruiseCost(48,1e-9,[](std::size_t){return 0.;}),200.,1e-12);
 EXPECT_NEAR(cruiseCost(48,1e-300,[](std::size_t){return 0.;}),200.,1e-12);
}

TEST(CruiseObjective,StopCapsAt200AndReverseExceedsIt){
 // Constant stop pays exactly 200: finite, well below the 200k critical gap
 // and the 1e6 CostCritic collision term.
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t){return 0.;}),200.,1e-12);
 // Reverse goes through the real cruiseDeficitSq, so it pays more than a stop.
 EXPECT_GT(cruiseCost(48,.05,[](std::size_t){return -.5;}),200.);
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t){return -.5;}),
   200.*cruiseDeficitSq(-.5),1e-12);
 EXPECT_TRUE(std::isfinite(cruiseCost(48,.05,[](std::size_t){return -1e3;})));
 // Non-finite speed still pays the full deficit instead of free cruise.
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t){return std::nan("");}),200.,1e-12);
 EXPECT_NEAR(cruiseCost(2,.05,[](std::size_t i){return i?std::nan(""):.40;}),200.,1e-12);
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t){return std::numeric_limits<double>::infinity();}),200.,1e-12);
}

TEST(PassingAnchor,AnchoredBodyPinsLateralAndKeepsAlong){
 // Axis +x: anchoring the .08m body-line jitter must not move the measured
 // lateral line, and the along projection is untouched.
 const auto base=anchoredBody(1.4,2.,1.,0.,2.);
 EXPECT_NEAR(base[0],1.4,1e-12);EXPECT_NEAR(base[1],2.,1e-12);
 for(double jitter:{-.08,0.,.08}){
  const auto b=anchoredBody(1.4,2.+jitter,1.,0.,2.);
  EXPECT_NEAR(-0.*b[0]+1.*b[1],2.,1e-12);
  EXPECT_NEAR(1.*b[0],1.4,1e-12);
 }
 // Mirrored/arbitrary axis: lateral pinned to the anchor at fixed along.
 for(double a:{0.,.22,1.1,-2.92}){
  const double cr=std::cos(a),sr=std::sin(a);
  for(double along:{.5,2.4}){
   for(double lateral:{-.52,-.44}){
    const double px=along*cr-lateral*sr,py=along*sr+lateral*cr;
    const double anchor=-sr*px+cr*py;
    for(double jitter:{-.08,0.,.08}){
     const auto b=anchoredBody(px+jitter*sr,py-jitter*cr,cr,sr,anchor);
     EXPECT_NEAR(cr*b[0]+sr*b[1],along,1e-12);
     EXPECT_NEAR(-sr*b[0]+cr*b[1],anchor,1e-12);
    }
   }
  }
 }
}

TEST(PassingAnchor,GuidancePenaltiesInvariantAcrossLateralJitter){
 // Raw body line -.44 <-> -.52 must not change deficit, heading or overshoot:
 // the critic feeds these the anchored body line only.
 for(double a:{0.,.22,1.1,-2.92}){
  const double cr=std::cos(a),sr=std::sin(a),axis_yaw=std::atan2(sr,cr);
  for(double side:{1.,-1.}){
   for(double lane:{.70,.80}){
    const double along=1.3,lateral=side*.44;
    const double px=along*cr-lateral*sr,py=along*sr+lateral*cr;
    const double anchor=-sr*px+cr*py;
    const auto base=anchoredBody(px,py,cr,sr,anchor);
    for(double j:{-.08,0.,.08}){
     const auto b=anchoredBody(px+j*sr,py-j*cr,cr,sr,anchor);
     EXPECT_NEAR(b[0],base[0],1e-12);EXPECT_NEAR(b[1],base[1],1e-12);
     const double dx=.9-base[0],dy=-.3-base[1];
     EXPECT_DOUBLE_EQ(passingObservedDeficit(dx,dy,cr,sr,side,lane),
       passingObservedDeficit(.9-b[0],-.3-b[1],cr,sr,side,lane));
     EXPECT_DOUBLE_EQ(passingObservedOvershoot(dx,dy,cr,sr,side,lane),
       passingObservedOvershoot(.9-b[0],-.3-b[1],cr,sr,side,lane));
     const double observed=side*(-sr*dx+cr*dy);
     const double jittered=side*(-sr*(.9-b[0])+cr*(-.3-b[1]));
     EXPECT_NEAR(jittered,observed,1e-12);
     EXPECT_DOUBLE_EQ(passingHeadingPenalty(axis_yaw+.15,axis_yaw,observed,side,lane),
       passingHeadingPenalty(axis_yaw+.15,axis_yaw,jittered,side,lane));
    }
   }
  }
 }
}

TEST(PassingAnchor,LiveGapStillFollowsBodyWhileAnchoredLineHolds){
 const auto pinned=anchoredBody(2.,.44,1.,0.,.44);
 const auto jittered=anchoredBody(2.,.52,1.,0.,.44);
 EXPECT_DOUBLE_EQ(pinned[1],jittered[1]);
 // Physical predicted gap keeps the live body movement, so a real approach is
 // still charged even when the passing line is anchored.
 EXPECT_GT(std::abs(predictedGap(2.,-.30,0.,2.,.52,0.,0.,0.)-
   predictedGap(2.,-.30,0.,2.,.44,0.,0.,0.)),.05);
}

TEST(PassingAnchor,CrossingVetoReadsLiveMotionNotAnchoredLine){
 const auto b=anchoredBody(2.,.44,1.,0.,.44);
 EXPECT_TRUE(crossingAhead(0.,0.,b[0],b[1],0.,.35,1.,0.));
 EXPECT_FALSE(crossingAhead(0.,0.,b[0],b[1],0.,0.,1.,0.));
 // The crossing gate is independent of the passing anchor: blocking the lane
 // never disables the transverse-veto scan.
 EXPECT_TRUE(crossingAhead(0.,0.,2.,.44,0.,-.35,1.,0.));
}

TEST(PassingAnchor,DualValidationVetoesWhenEitherFrameBlocked){
 // Mirrors the critic wiring: probeLIVE || (committed && probeFROZEN).
 auto side_blocked=[](bool live,bool frozen,bool committed){
  return live||(frozen&&committed);
 };
 EXPECT_TRUE(side_blocked(true,false,true));
 EXPECT_TRUE(side_blocked(false,true,true));
 EXPECT_TRUE(side_blocked(true,true,true));
 EXPECT_FALSE(side_blocked(false,false,true));
 // Uncommitted bodies validate the live frame only.
 EXPECT_FALSE(side_blocked(false,true,false));
 EXPECT_FALSE(side_blocked(false,false,false));
}

TEST(PassingAnchorState,InitialCommitAnchorsRevalidationAndTouchKeepIt){
 PassingState state;
 EXPECT_DOUBLE_EQ(state.anchor,0.);
 // cr=1,sr=0, body (1,2): anchor is the lateral projection, 2.
 state.commit(1.,.8,5.,1.,2.,.3,0.,100.,1.,0.,0.,0.);
 EXPECT_DOUBLE_EQ(state.anchor,2.);
 // Revalidation commit every cycle keeps the original anchor even though the
 // raw body line drifted .08 laterally.
 state.commit(1.,.8,5.,1.08,2.08,.3,0.,100.2,1.,0.,0.,0.);
 EXPECT_DOUBLE_EQ(state.anchor,2.);
 state.touch(1.1,2.1,.3,0.,100.4);
 EXPECT_DOUBLE_EQ(state.anchor,2.);
 // A new goal clears validity, so the next commit re-anchors.
 state.prepare(100.6,0.,0.,false,.6);
 EXPECT_TRUE(state.valid());
 state.prepare(100.8,2.06,0.,false,.6);
 EXPECT_FALSE(state.valid());
 EXPECT_DOUBLE_EQ(state.anchor,0.);
 state.commit(1.,.8,6.,1.1,2.5,.3,0.,101.,1.,0.,0.,0.);
 EXPECT_DOUBLE_EQ(state.anchor,2.5);
}

TEST(PassingAnchorState,FrozenAxisAnchorIsSignedLateralProjection){
 PassingState state;
 // cr=0,sr=1 (axis +y): anchor = -sr*px+cr*py = -1 for body (1,2).
 state.commit(-1.,.8,7.,1.,2.,0.,.3,101.,0.,1.,0.,0.);
 EXPECT_DOUBLE_EQ(state.anchor,-1.);
 state.commit(-1.,.8,7.,1.,2.2,0.,.3,101.2,0.,1.,0.,0.);
 EXPECT_DOUBLE_EQ(state.anchor,-1.);
 state.touch(1.,2.4,0.,.3,101.4);
 EXPECT_DOUBLE_EQ(state.anchor,-1.);
 state.clear();
 EXPECT_DOUBLE_EQ(state.anchor,0.);
}

TEST(PassingState,CommitSurvivesReplanAndTrackNoiseButExpiresAndResets){
 PassingState state;
 EXPECT_FALSE(state.prepare(100.,0.,0.,false,.6));
 state.commit(1.,.8,5.,1.,2.,.3,0.,100.,1.,0.,0.,0.);
 EXPECT_TRUE(state.valid());EXPECT_DOUBLE_EQ(state.distance,.8);
 // Same goal at next cycles keeps the commit; track noise still matches.
 EXPECT_TRUE(state.prepare(100.2,0.,0.,false,.6));
 state.touch(1.01,1.99,.31,.01,100.2);
 EXPECT_TRUE(state.valid());
 EXPECT_TRUE(commitMatches(5.,1.01,1.99,.31,.01,100.25,5.,1.,2.,.3,0.,100.2));
 // TTL expiry clears even if prepare sees a live goal.
 EXPECT_FALSE(state.prepare(100.9,0.,0.,false,.6));
 EXPECT_FALSE(state.valid());
 // Track loss and any negative clock jump clear immediately.
 state.commit(1.,.8,10.,1.,2.,.3,0.,200.,1.,0.,0.,0.);
 EXPECT_FALSE(state.prepare(200.1,0.,0.,true,.6));
 state.commit(1.,.8,10.,1.,2.,.3,0.,300.,1.,0.,0.,0.);
 EXPECT_FALSE(state.prepare(299.999,0.,0.,false,.6));
 EXPECT_FALSE(state.valid());
 // Same-goal replan keeps; small goal shift (>5cm) clears.
 state.commit(1.,.8,20.,1.,2.,.3,0.,400.,1.,0.,2.,0.);
 EXPECT_TRUE(state.prepare(400.2,2.,0.,false,.6));
 EXPECT_FALSE(state.prepare(400.4,2.06,0.,false,.6));
 EXPECT_FALSE(state.valid());
}

// Drive one settle epoch the way the critic does: settle BEFORE prepare, so the
// step dt comes from the previous cycle's prepare stamp. Clock advances from
// start so a later run on the same state does not look rewound.
static double settleRun(PassingState & s,double lateral,double start,double elapsed,
  double step,double front=3.){
 const long n=std::lround(elapsed/step);
 double t=start;
 for(long i=0;i<n;++i){
  t=start+(i+1)*step;
  s.settleAnchor(2.,lateral,t,front);
  s.prepare(t,0.,0.,false,.6);
 }
 return t;
}

TEST(PassingAnchorState,FreshStoppedLineSettlesToRouteReferenceWhileFar){
 // Runtime: initial stopped-body line -.68 is biased .16 against the later
 // settled -.52. The frozen early line steered the wrong route (46 crawls,
 // min gap .06). The route reference must converge while the body is far.
 PassingState s;
 s.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 EXPECT_DOUBLE_EQ(s.anchor,-.68);
 EXPECT_NEAR(-.52-s.anchor,.16,1e-12);
 settleRun(s,-.52,0.,2.,.05);
 EXPECT_LT(std::abs(s.anchor+.52),.003);
 // Residual is exactly the e^-4 tail of the .16 initial bias, not noise.
 EXPECT_NEAR(s.anchor,-.52-.16*std::exp(-4.),1e-6);
}

TEST(PassingAnchorState,SameElapsedSettlesSameAtDifferentSampling){
 // tau is fixed in seconds, so .05 and .10 sampling reach the same anchor for
 // the same elapsed time: the decay must not depend on the cycle rate.
 PassingState a,b;
 a.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 b.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 settleRun(a,-.52,0.,1.,.05);
 settleRun(b,-.52,0.,1.,.10);
 EXPECT_NEAR(a.anchor,b.anchor,1e-9);
 EXPECT_NEAR(a.anchor,-.52-.16*std::exp(-2.),1e-6);
}

TEST(PassingAnchorState,SingleSettleStepClampsAtHalfSecond){
 // A long gap between samples is clamped to .5s: one step cannot jump the
 // whole anchor onto a single noisy far sample.
 PassingState s;
 s.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 s.settleAnchor(2.,-.52,100.,3.);
 EXPECT_NEAR(s.anchor,-.68+.16*(1.-std::exp(-1.)),1e-12);
}

TEST(PassingAnchorState,NearBodyFreezesAndRetreatFarResumes){
 // At or inside the 2m freeze line the reference stays put: a close body's
 // line is the guidance frame, not a route reference.
 for(double front:{2.,1.5,.5,0.,-1.}){
  PassingState s;
  s.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
  s.settleAnchor(2.,-.52,1.,front);
  EXPECT_DOUBLE_EQ(s.anchor,-.68);
 }
 // Retreating beyond 2m allows the settle again.
 PassingState s;
 s.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 s.settleAnchor(2.,-.52,.05,2.);
 EXPECT_DOUBLE_EQ(s.anchor,-.68);
 s.prepare(.05,0.,0.,false,.6);
 for(double t:{.55,1.05,1.55}){
  s.settleAnchor(2.,-.52,t,3.);
  s.prepare(t,0.,0.,false,.6);
 }
 EXPECT_LT(std::abs(s.anchor+.52),.01);
}

TEST(PassingAnchorState,SettleMovesOnlyRouteReferenceAnchor){
 PassingState s;
 s.commit(1.,.80,5.,2.,-.68,.3,-.05,0.,1.,0.,0.,0.);
 s.settleAnchor(2.,-.52,3.,3.);
 EXPECT_NEAR(s.anchor,-.68+.16*(1.-std::exp(-1.)),1e-12);
 EXPECT_DOUBLE_EQ(s.side,1.);EXPECT_DOUBLE_EQ(s.distance,.80);
 EXPECT_DOUBLE_EQ(s.born,5.);EXPECT_DOUBLE_EQ(s.x,2.);EXPECT_DOUBLE_EQ(s.y,-.68);
 EXPECT_DOUBLE_EQ(s.vx,.3);EXPECT_DOUBLE_EQ(s.vy,-.05);
 EXPECT_DOUBLE_EQ(s.last,0.);EXPECT_DOUBLE_EQ(s.cr,1.);EXPECT_DOUBLE_EQ(s.sr,0.);
}

TEST(PassingAnchorState,NonFiniteInputRewindAndInvalidStateLeaveAnchor){
 PassingState s;
 s.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 s.settleAnchor(2.,-.52,1.,3.);
 EXPECT_GT(s.anchor,-.68);
 const double base=s.anchor;
 for(double bad:{std::nan(""),std::numeric_limits<double>::infinity(),
   -std::numeric_limits<double>::infinity()}){
  PassingState px_bad=s;px_bad.settleAnchor(bad,-.52,2.,3.);
  EXPECT_DOUBLE_EQ(px_bad.anchor,base);
  PassingState py_bad=s;py_bad.settleAnchor(2.,bad,2.,3.);
  EXPECT_DOUBLE_EQ(py_bad.anchor,base);
  PassingState now_bad=s;now_bad.settleAnchor(2.,-.52,bad,3.);
  EXPECT_DOUBLE_EQ(now_bad.anchor,base);
  PassingState front_bad=s;front_bad.settleAnchor(2.,-.52,2.,bad);
  EXPECT_DOUBLE_EQ(front_bad.anchor,base);
 }
 // Clock rewind gives dt<=0: no settle move. Reset stays prepare's job.
 PassingState r;
 r.commit(1.,.80,5.,1.,-.68,.3,0.,10.,1.,0.,0.,0.);
 EXPECT_TRUE(r.prepare(10.1,0.,0.,false,.6));
 const double kept=r.anchor;
 r.settleAnchor(2.,-.52,10.05,3.);
 EXPECT_DOUBLE_EQ(r.anchor,kept);
 // No commit: nothing to settle.
 PassingState none;
 none.settleAnchor(2.,-.52,1.,3.);
 EXPECT_DOUBLE_EQ(none.anchor,0.);
}

TEST(PassingAnchorState,GoalChangeAndTtlClearSettledAnchor){
 PassingState goal;
 goal.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 goal.settleAnchor(2.,-.52,.3,3.);
 EXPECT_GT(goal.anchor,-.68);
 EXPECT_FALSE(goal.prepare(.4,2.06,0.,false,.6));
 EXPECT_DOUBLE_EQ(goal.anchor,0.);
 PassingState ttl;
 ttl.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 ttl.settleAnchor(2.,-.52,1.,3.);
 EXPECT_GT(ttl.anchor,-.68);
 EXPECT_FALSE(ttl.prepare(2.,0.,0.,false,.6));
 EXPECT_DOUBLE_EQ(ttl.anchor,0.);
}

TEST(PassingAnchorState,SettleBeforePrepareMovesBecausePrepareEndsEpoch){
 // Critic loop order: identity match, settle with the live epoch clock, then
 // prepare. Reversing the two leaves dt=0 and the anchor never settles.
 PassingState before;
 before.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 before.settleAnchor(2.,-.52,.1,3.);
 EXPECT_GT(before.anchor,-.68);
 EXPECT_TRUE(before.prepare(.1,0.,0.,false,.6));
 EXPECT_GT(before.anchor,-.68);
 PassingState after;
 after.commit(1.,.80,5.,1.,-.68,.3,0.,0.,1.,0.,0.,0.);
 EXPECT_TRUE(after.prepare(.1,0.,0.,false,.6));
 const double frozen_now=after.anchor;
 after.settleAnchor(2.,-.52,.1,3.);
 EXPECT_DOUBLE_EQ(after.anchor,frozen_now);
}

TEST(FarCruise,RequiresEverySampleClearIncludingEndpoint){
 EXPECT_TRUE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,2.,0,-.5,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,1.2,-.4,0,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,0,0,4.7,0,-.5,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,NAN,0,0,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,0,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,-.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,INFINITY,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,NAN,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,.05,-.5,.3));
 // Only the endpoint violates the gap: floor-only sampling would miss it.
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,1.45,0,-.5,0,1,.5,.5,.3));
}

TEST(StaticCruise,OptionalTargetPreservesDefaultAndUsesSignedDeficit){
 for(double v:{-.5,0.,.1,.3,.4,.55,.8}){
  EXPECT_DOUBLE_EQ(cruiseDeficitSq(v),cruiseDeficitSq(v,.40));
  EXPECT_DOUBLE_EQ(cruiseCost(48,.05,[&](std::size_t){return v;}),cruiseCost(48,.05,[&](std::size_t){return v;},.40));
 }
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(.55,.55),0.);
 EXPECT_GT(cruiseDeficitSq(.4,.55),0.);
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(0.,.55),1.);
 EXPECT_GT(cruiseDeficitSq(-.5,.55),1.);
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(NAN,.55),1.);
 EXPECT_DOUBLE_EQ(cruiseDeficitSq(INFINITY,.55),1.);
 EXPECT_DOUBLE_EQ(cruiseCost(48,.05,[](std::size_t){return .55;},.55),0.);
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t){return 0.;},.55),200.,1e-12);
 EXPECT_GT(cruiseCost(48,.05,[](std::size_t){return -.5;},.55),200.);
}
TEST(StaticCruise,TargetGuardsAndFirstSecondWindow){
 for(double target:{0.,-1.,double(NAN),double(INFINITY)}){
  EXPECT_DOUBLE_EQ(cruiseDeficitSq(.1,target),1.);
  EXPECT_DOUBLE_EQ(cruiseCost(48,.05,[](std::size_t){return .1;},target),0.);
 }
 EXPECT_DOUBLE_EQ(cruiseCost(48,.05,[](std::size_t i){return i<=20?.55:0.;},.55),0.);
 EXPECT_NEAR(cruiseCost(48,.05,[](std::size_t i){return i==20?0.:.55;},.55),10.,1e-12);
 EXPECT_DOUBLE_EQ(cruiseCost(48,.05,[](std::size_t i){return i==21?0.:.55;},.55),0.);
 EXPECT_NEAR(cruiseCost(3,.05,[](std::size_t i){return i==1?0.:.55;},.55),100.,1e-12);
 EXPECT_NEAR(cruiseCost(3,1e-300,[](std::size_t){return 0.;},.55),200.,1e-12);
 EXPECT_DOUBLE_EQ(cruiseCost(1,.05,[](std::size_t){return 0.;},.55),0.);
 for(double dt:{0.,-1.,double(NAN),double(INFINITY)})EXPECT_DOUBLE_EQ(cruiseCost(48,dt,[](std::size_t){return 0.;},.55),0.);
 EXPECT_FALSE(cruiseActive(true,1.4,1.,0.,1.,0.));
 EXPECT_FALSE(cruiseActive(true,10.,0.,1.,1.,0.));
 EXPECT_TRUE(cruiseActive(true,10.,1.,0.,1.,0.));
}

TEST(RouteAxis, StableCardinalDirection){
 // Straight West:
 auto a1 = routeAxis(-3.0, 0.0, 0.0);
 EXPECT_DOUBLE_EQ(a1[0], -1.0); EXPECT_DOUBLE_EQ(a1[1], 0.0);

 // 0.9m lateral detour in 3.0m longitudinal:
 auto a2 = routeAxis(-3.0, 0.9, 0.0);
 EXPECT_DOUBLE_EQ(a2[0], -1.0); EXPECT_DOUBLE_EQ(a2[1], 0.0);

 // 0.5m lateral deviation over 3.0m:
 auto a3 = routeAxis(-3.0, 0.5, 0.0);
 EXPECT_DOUBLE_EQ(a3[0], -1.0); EXPECT_DOUBLE_EQ(a3[1], 0.0);

 // Sharp L-turn (equal components):
 auto a4 = routeAxis(-2.0, 2.0, 0.0);
 EXPECT_DOUBLE_EQ(a4[0], 0.0); EXPECT_DOUBLE_EQ(a4[1], 0.0);
}

TEST(PassingSide, PreferRobotSideUnlessCloseToCenter){
 // Robot at -0.31, path at +0.70 -> robot side (-1.0)
 EXPECT_DOUBLE_EQ(passingSide(-0.31, 0.70), -1.0);

 // Robot at 0.05 (near center), path at -0.70 -> path side (-1.0)
 EXPECT_DOUBLE_EQ(passingSide(0.05, -0.70), -1.0);

 // Robot at 0.05, path at 0.05 -> robot side (+1.0)
 EXPECT_DOUBLE_EQ(passingSide(0.05, 0.05), 1.0);
}

TEST(CommitAxis, CommitAxisValidInvariant){
 // Orthogonal commit (0, 1) vs route (-1, 0) -> invalid
 EXPECT_FALSE(commitAxisValid(0.0, 1.0, -1.0, 0.0));

 // Aligned commit (-1, 0.1) vs route (-1, 0) -> valid
 EXPECT_TRUE(commitAxisValid(-1.0, 0.1, -1.0, 0.0));

 // Route is degenerate/zero -> keep commit (valid)
 EXPECT_TRUE(commitAxisValid(-1.0, 0.0, 0.0, 0.0));

 // Commit axis itself degenerate -> invalid
 EXPECT_FALSE(commitAxisValid(0.0, 0.0, -1.0, 0.0));
}

TEST(LaneProbe, BodySampleOutsideCostmapIgnored){
 // Scenario 1: body outside costmap (inside=false, cost=255) for shift=0, but inside for robot shift
 auto lookup_body_outside = [](double x, double y) -> std::pair<bool, uint8_t> {
  // If x > 4.0 (near body at 5.0), return outside; else inside cost 0
  if(x > 4.0) return {false, 255};
  return {true, 0};
 };
 // rx=0, ry=0, bx=5, by=0, cr=-1, sr=0, sign=1, dist=0.8
 EXPECT_FALSE(laneProbeBlocked(0.0, 0.0, 5.0, 0.0, -1.0, 0.0, 1.0, 0.8, lookup_body_outside));

 // Scenario 2: body probe inside costmap with cost 254 -> blocked
 auto lookup_body_lethal = [](double x, double y) -> std::pair<bool, uint8_t> {
  if(x > 4.0) return {true, 254};
  return {true, 0};
 };
 EXPECT_TRUE(laneProbeBlocked(0.0, 0.0, 5.0, 0.0, -1.0, 0.0, 1.0, 0.8, lookup_body_lethal));

 // Scenario 3: robot probe (1m ahead, x ~ 1.0) outside costmap -> blocked
 auto lookup_robot_outside = [](double x, double y) -> std::pair<bool, uint8_t> {
  if(x < 2.0) return {false, 255};
  return {true, 0};
 };
 EXPECT_TRUE(laneProbeBlocked(0.0, 0.0, 5.0, 0.0, -1.0, 0.0, 1.0, 0.8, lookup_robot_outside));

 // Scenario 4: Thin 0.15m wall between body and passing lane (e.g. at y in [0.45, 0.60] for sign=1, dist=0.8)
 // Must be blocked by raycast continuity check
 auto lookup_thin_wall = [](double x, double y) -> std::pair<bool, uint8_t> {
  (void)x;
  if(std::abs(y) >= 0.45 && std::abs(y) <= 0.60) return {true, 254}; // thin wall between body y=0 and lane y=0.8
  return {true, 0};
 };
 EXPECT_TRUE(laneProbeBlocked(0.0, 0.0, 5.0, 0.0, -1.0, 0.0, 1.0, 0.8, lookup_thin_wall));
}
