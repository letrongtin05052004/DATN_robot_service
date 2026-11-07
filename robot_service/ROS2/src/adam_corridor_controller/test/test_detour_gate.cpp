#include <gtest/gtest.h>
#include "adam_corridor_controller/detour_gate_logic.hpp"

using namespace adam_corridor_controller;

TEST(DetourGateTest, EmptyPathHandling)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> empty_cand;
  std::vector<Point2D> bodies;

  auto res = gate.update(0.0, robot, empty_cand, bodies);
  EXPECT_TRUE(res.empty());
  EXPECT_FALSE(gate.isHolding());
}

TEST(DetourGateTest, NormalTrackingNoDetour)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand1 = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies;

  // Step 1: Initialize with normal path
  auto res1 = gate.update(0.0, robot, cand1, bodies);
  EXPECT_FALSE(gate.isHolding());
  EXPECT_EQ(res1.size(), 4u);

  // Step 2: Next cycle with slight update (length change < 5m)
  std::vector<Point2D> cand2 = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.5, 0.0}};
  auto res2 = gate.update(0.1, robot, cand2, bodies);
  EXPECT_FALSE(gate.isHolding());
  EXPECT_EQ(res2.back().x, 3.5);
}

TEST(DetourGateTest, StaticDetourPassesThrough)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}}; // len = 3m
  std::vector<Point2D> bodies; // No dynamic bodies -> static obstacle

  // Initialize direct path
  gate.update(0.0, robot, cand_direct, bodies);
  EXPECT_FALSE(gate.isHolding());

  // Detour path: 90m around building
  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 90; ++i) {
    cand_detour.push_back({0.0, static_cast<double>(i)});
  }

  // When blocked by static obstacle (no dynamic bodies), DetourGate MUST NOT hold!
  auto res = gate.update(0.5, robot, cand_detour, bodies);
  EXPECT_FALSE(gate.isHolding());
  EXPECT_EQ(res.size(), 91u); // Directly passed through
}

TEST(DetourGateTest, DynamicDetourTriggersAndHolds)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0}; // facing +X
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies;

  // Initialize direct path
  gate.update(0.0, robot, cand_direct, bodies);

  // Dynamic body appears at (1.5, 0.1), 1.5m ahead, 0.1m from path
  bodies.push_back({1.5, 0.1});

  // Planner produces 89m detour
  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 89; ++i) {
    cand_detour.push_back({0.0, static_cast<double>(i)});
  }

  auto res = gate.update(0.5, robot, cand_detour, bodies);
  EXPECT_TRUE(gate.isHolding());
  EXPECT_DOUBLE_EQ(gate.holdStartTime(), 0.5);
  EXPECT_EQ(res.size(), 4u); // Holds old direct path!
  EXPECT_EQ(res.back().x, 3.0);
}

TEST(DetourGateTest, HoldExitsWhenPathClears)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies = {{1.5, 0.0}};

  gate.update(0.0, robot, cand_direct, bodies);

  // Trigger detour hold
  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 89; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});
  gate.update(0.5, robot, cand_detour, bodies);
  EXPECT_TRUE(gate.isHolding());

  // Obstacle clears, planner returns short path again (len = 2.5m)
  std::vector<Point2D> cand_cleared = {{0.5, 0.0}, {1.5, 0.0}, {3.0, 0.0}};
  auto res = gate.update(2.0, robot, cand_cleared, bodies);

  EXPECT_FALSE(gate.isHolding()); // Condition A is false -> hold released!
  EXPECT_EQ(res.size(), 3u);
  EXPECT_EQ(res[0].x, 0.5);
}

TEST(DetourGateTest, HoldExitsWhenBodyDisappearsMidway)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies = {{1.5, 0.0}};

  gate.update(0.0, robot, cand_direct, bodies);

  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 89; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  gate.update(1.0, robot, cand_detour, bodies);
  EXPECT_TRUE(gate.isHolding());

  // Still present at t = 2.0s
  gate.update(2.0, robot, cand_detour, bodies);
  EXPECT_TRUE(gate.isHolding());

  // Body disappears after t = 2.0s
  std::vector<Point2D> no_bodies;
  gate.update(2.5, robot, cand_detour, no_bodies);
  EXPECT_TRUE(gate.isHolding()); // 0.5s without body <= 1.0s grace period

  gate.update(2.9, robot, cand_detour, no_bodies);
  EXPECT_TRUE(gate.isHolding()); // 0.9s without body, still holding

  // At t = 3.1s (1.1s > 1.0s without body)
  auto res = gate.update(3.1, robot, cand_detour, no_bodies);
  EXPECT_FALSE(gate.isHolding()); // Hold released due to body lost grace!
  EXPECT_EQ(res.size(), 90u);    // Detour path accepted
}

TEST(DetourGateTest, HoldExitsOn12sTimeout)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies = {{1.5, 0.0}};

  gate.update(0.0, robot, cand_direct, bodies);

  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 89; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  gate.update(1.0, robot, cand_detour, bodies);
  EXPECT_TRUE(gate.isHolding());

  // Keep seeing body at t = 10.0s (held 9s)
  gate.update(10.0, robot, cand_detour, bodies);
  EXPECT_TRUE(gate.isHolding());

  // At t = 13.1s (held 12.1s > 12.0s max timeout)
  auto res = gate.update(13.1, robot, cand_detour, bodies);
  EXPECT_FALSE(gate.isHolding()); // Timeout reached -> hold released!
  EXPECT_EQ(res.size(), 90u);     // Detour path accepted
}

TEST(DetourGateTest, BodyOutsideCriteriaDoesNotTriggerHold)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0}; // facing +X
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  gate.update(0.0, robot, cand_direct, {});

  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 89; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  // Case A: Body is behind robot (x = -1.0)
  std::vector<Point2D> body_behind = {{-1.0, 0.0}};
  gate.update(0.5, robot, cand_detour, body_behind);
  EXPECT_FALSE(gate.isHolding());

  // Case B: Body is too far forward (x = 4.0 > 3.0m)
  std::vector<Point2D> body_far = {{4.0, 0.0}};
  gate.update(0.6, robot, cand_detour, body_far);
  EXPECT_FALSE(gate.isHolding());

  // Case C: Body is too far laterally (y = 1.0 > 0.765m)
  std::vector<Point2D> body_wide = {{1.5, 1.0}};
  gate.update(0.7, robot, cand_detour, body_wide);
  EXPECT_FALSE(gate.isHolding());
}

TEST(DetourGateTest, ResetClearsState)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies = {{1.5, 0.0}};

  gate.update(0.0, robot, cand_direct, bodies);

  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 89; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  gate.update(1.0, robot, cand_detour, bodies);
  EXPECT_TRUE(gate.isHolding());

  gate.reset();
  EXPECT_FALSE(gate.isHolding());
  EXPECT_TRUE(gate.heldPath().empty());
}

// =============================================================================
// Mutation Tests: Proving that removing (b), timeout, or grace fails requirements
// =============================================================================

class MutantNoTimeout : public DetourGateLogic
{
public:
  MutantNoTimeout()
  : DetourGateLogic([]() {
      DetourGateConfig cfg;
      cfg.max_hold_duration = std::numeric_limits<double>::infinity(); // MUTATION: no timeout
      return cfg;
    }())
  {}
};

class MutantNoGrace : public DetourGateLogic
{
public:
  MutantNoGrace()
  : DetourGateLogic([]() {
      DetourGateConfig cfg;
      cfg.body_lost_grace = std::numeric_limits<double>::infinity(); // MUTATION: no grace release
      return cfg;
    }())
  {}
};

TEST(DetourGateMutationTest, MutantNoCondB_FailsStaticDetourRequirement)
{
  DetourGateLogic real_gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies; // static obstacle: no dynamic bodies

  real_gate.update(0.0, robot, cand_direct, bodies);
  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 90; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  // Proves that cond_a alone is true for detour (90m vs 3m), so a mutant omitting cond_b WOULD turn RED
  double cand_len = 0.0, rem_len = 0.0;
  bool cond_a = real_gate.evalConditionA(cand_detour, {robot.x, robot.y}, cand_len, rem_len);
  bool cond_b = real_gate.evalConditionB(robot, bodies);
  EXPECT_TRUE(cond_a);
  EXPECT_FALSE(cond_b);

  // Under real logic with cond_b check, static detour does not hold
  auto res_real = real_gate.update(0.5, robot, cand_detour, bodies);
  EXPECT_FALSE(real_gate.isHolding());
  EXPECT_EQ(res_real.size(), 91u);
}

TEST(DetourGateMutationTest, MutantNoTimeout_FailsMaxDurationRequirement)
{
  DetourGateLogic real_gate;
  MutantNoTimeout mutant_gate;

  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies = {{1.5, 0.0}};
  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 89; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  real_gate.update(0.0, robot, cand_direct, bodies);
  mutant_gate.update(0.0, robot, cand_direct, bodies);

  real_gate.update(1.0, robot, cand_detour, bodies);
  mutant_gate.update(1.0, robot, cand_detour, bodies);
  EXPECT_TRUE(real_gate.isHolding());
  EXPECT_TRUE(mutant_gate.isHolding());

  // At t = 13.1s (> 12.0s max timeout):
  auto res_real = real_gate.update(13.1, robot, cand_detour, bodies);
  auto res_mutant = mutant_gate.update(13.1, robot, cand_detour, bodies);

  // Real logic MUST release hold
  EXPECT_FALSE(real_gate.isHolding());
  EXPECT_EQ(res_real.size(), 90u);

  // Mutant without timeout fails requirement (remains stuck in hold)
  EXPECT_TRUE(mutant_gate.isHolding());
  EXPECT_EQ(res_mutant.size(), 4u);
}

TEST(DetourGateMutationTest, MutantNoGrace_FailsBodyLostReleaseRequirement)
{
  DetourGateLogic real_gate;
  MutantNoGrace mutant_gate;

  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> bodies = {{1.5, 0.0}};
  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 89; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  real_gate.update(0.0, robot, cand_direct, bodies);
  mutant_gate.update(0.0, robot, cand_direct, bodies);

  real_gate.update(1.0, robot, cand_detour, bodies);
  mutant_gate.update(1.0, robot, cand_detour, bodies);

  // Body disappears after t = 2.0s
  std::vector<Point2D> no_bodies;
  real_gate.update(2.0, robot, cand_detour, bodies);
  mutant_gate.update(2.0, robot, cand_detour, bodies);

  // At t = 3.1s (1.1s > 1.0s grace without body):
  auto res_real = real_gate.update(3.1, robot, cand_detour, no_bodies);
  auto res_mutant = mutant_gate.update(3.1, robot, cand_detour, no_bodies);

  // Real logic MUST release hold when body leaves
  EXPECT_FALSE(real_gate.isHolding());
  EXPECT_EQ(res_real.size(), 90u);

  // Mutant without grace release fails requirement (remains stuck holding old path)
  EXPECT_TRUE(mutant_gate.isHolding());
  EXPECT_EQ(res_mutant.size(), 4u);
}

TEST(DetourGateTest, HoldSustainedWhenBodyMovingAway)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct;
  for (int i = 0; i <= 30; ++i) cand_direct.push_back({static_cast<double>(i), 0.0});

  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 90; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  gate.update(0.0, robot, cand_direct, {});

  // Body starts at (1.0, 0.0) at t = 1.0s -> triggers hold
  std::vector<Point2D> body_t1 = {{1.0, 0.0}};
  gate.update(1.0, robot, cand_detour, body_t1);
  EXPECT_TRUE(gate.isHolding());

  // Body moves away along path at 0.35 m/s: x(t) = 1.0 + 0.35*(t - 1.0)
  // At t = 10.0s (held 9s): body at x = 1.0 + 0.35*9 = 4.15m
  Pose2D robot_t10{3.0, 0.0, 0.0};
  std::vector<Point2D> body_t10 = {{4.15, 0.0}};
  gate.update(10.0, robot_t10, cand_detour, body_t10);
  EXPECT_TRUE(gate.isHolding());
  EXPECT_TRUE(gate.isBodyMovingAway());

  // At t = 15.0s (total elapsed 14s > old 12s timeout):
  // Body at x = 1.0 + 0.35*14 = 5.90m, robot at x = 4.5m
  Pose2D robot_t15{4.5, 0.0, 0.0};
  std::vector<Point2D> body_t15 = {{5.90, 0.0}};
  auto res = gate.update(15.0, robot_t15, cand_detour, body_t15);

  // New logic: since body is moving away, gate MUST STILL HOLD direct path!
  EXPECT_TRUE(gate.isHolding());
  EXPECT_EQ(res.size(), 31u);
  EXPECT_EQ(res.back().x, 30.0);
}

TEST(DetourGateTest, HoldReleasesOn60sHardTimeoutEvenIfMoving)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct;
  for (int i = 0; i <= 30; ++i) cand_direct.push_back({static_cast<double>(i), 0.0});

  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 90; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  gate.update(0.0, robot, cand_direct, {});

  // Trigger at t = 1.0s
  gate.update(1.0, robot, cand_detour, {{1.0, 0.0}});
  EXPECT_TRUE(gate.isHolding());

  // Keep moving for 61s: body at x = 1.0 + 0.35*(t - 1.0), robot stays 1.5m behind
  // At t = 60.0s: body at 1.0 + 0.35*59 = 21.65m, robot at 20.0m
  Pose2D robot_t60{20.0, 0.0, 0.0};
  std::vector<Point2D> body_t60 = {{21.65, 0.0}};
  gate.update(60.0, robot_t60, cand_detour, body_t60);
  EXPECT_TRUE(gate.isHolding());

  // At t = 62.1s (> 60s hard ceiling): body at 22.385m, robot at 20.5m
  Pose2D robot_t62{20.5, 0.0, 0.0};
  std::vector<Point2D> body_t62 = {{22.385, 0.0}};
  auto res = gate.update(62.1, robot_t62, cand_detour, body_t62);
  EXPECT_FALSE(gate.isHolding()); // Hard ceiling reached -> hold released!
  EXPECT_EQ(res.size(), 91u);
}

TEST(DetourGateTest, HoldReleasesOn12sStationaryTimeoutAfterMoving)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct;
  for (int i = 0; i <= 30; ++i) cand_direct.push_back({static_cast<double>(i), 0.0});

  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 90; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  gate.update(0.0, robot, cand_direct, {});

  // Trigger at t = 1.0s
  gate.update(1.0, robot, cand_detour, {{1.0, 0.0}});

  // Body moves for 3s (until t = 4.0s, reaches x = 2.0)
  gate.update(4.0, robot, cand_detour, {{2.0, 0.0}});
  EXPECT_TRUE(gate.isHolding());

  // Body STOPS at x = 2.0 and remains stationary from t = 4.0s to t = 16.5s (12.5s > 12.0s)
  gate.update(10.0, robot, cand_detour, {{2.0, 0.0}});
  EXPECT_TRUE(gate.isHolding());

  auto res = gate.update(16.5, robot, cand_detour, {{2.0, 0.0}});
  EXPECT_FALSE(gate.isHolding()); // 12.5s stationary > 12s -> released!
  EXPECT_EQ(res.size(), 91u);
}

class MutantFlat12sTimeout : public DetourGateLogic
{
public:
  MutantFlat12sTimeout()
  : DetourGateLogic([]() {
      DetourGateConfig cfg;
      cfg.moving_speed_threshold = std::numeric_limits<double>::infinity(); // MUTATION: body never exempt from 12s timeout
      return cfg;
    }())
  {}
};

TEST(DetourGateMutationTest, MutantFlat12sTimeout_FailsMovingAwayRequirement)
{
  DetourGateLogic real_gate;
  MutantFlat12sTimeout mutant_gate;

  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct;
  for (int i = 0; i <= 30; ++i) cand_direct.push_back({static_cast<double>(i), 0.0});
  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 90; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  real_gate.update(0.0, robot, cand_direct, {});
  mutant_gate.update(0.0, robot, cand_direct, {});

  real_gate.update(1.0, robot, cand_detour, {{1.0, 0.0}});
  mutant_gate.update(1.0, robot, cand_detour, {{1.0, 0.0}});

  // Body moves at 0.35 m/s: at t = 14.0s (13s elapsed), x = 1.0 + 0.35*13 = 5.55m
  Pose2D robot_t14{4.0, 0.0, 0.0};
  std::vector<Point2D> body_t14 = {{5.55, 0.0}};

  Pose2D robot_t10{3.0, 0.0, 0.0};
  std::vector<Point2D> body_t10 = {{4.15, 0.0}};

  real_gate.update(10.0, robot_t10, cand_detour, body_t10);
  mutant_gate.update(10.0, robot_t10, cand_detour, body_t10);

  auto res_real = real_gate.update(14.0, robot_t14, cand_detour, body_t14);
  auto res_mutant = mutant_gate.update(14.0, robot_t14, cand_detour, body_t14);

  // Real logic keeps holding direct path
  EXPECT_TRUE(real_gate.isHolding());
  EXPECT_EQ(res_real.size(), 31u);

  // Flat 12s mutant prematurely releases hold at 13s, failing D4 requirement!
  EXPECT_FALSE(mutant_gate.isHolding());
  EXPECT_EQ(res_mutant.size(), 91u);
}

TEST(DetourGateErrorCodeTest, FailWhenNoPath)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> out;
  bool ok = gate.updateWithErrorCode(0.0, robot, 101, {}, {{1.0, 0.0}}, out);
  EXPECT_FALSE(ok);
}

TEST(DetourGateErrorCodeTest, FailWhenStaticObstacleOnly)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  gate.setHeldPath(direct);
  std::vector<Point2D> out;
  bool ok = gate.updateWithErrorCode(0.0, robot, 101, direct, {}, out);
  EXPECT_FALSE(ok);
}

TEST(DetourGateErrorCodeTest, HoldSuccessWhenDynamicPersonBlocks)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  gate.setHeldPath(direct);
  std::vector<Point2D> out;
  std::vector<Point2D> bodies = {{1.5, 0.0}};
  bool ok = gate.updateWithErrorCode(0.0, robot, 101, direct, bodies, out);
  EXPECT_TRUE(ok);
  EXPECT_TRUE(gate.isHolding());
  EXPECT_EQ(out.size(), direct.size());
}

TEST(DetourGateErrorCodeTest, FailWhenPersonStationaryOver12s)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  gate.setHeldPath(direct);
  std::vector<Point2D> out;
  std::vector<Point2D> bodies = {{1.5, 0.0}};
  gate.updateWithErrorCode(0.0, robot, 101, direct, bodies, out);
  bool ok13 = gate.updateWithErrorCode(13.0, robot, 101, direct, bodies, out);
  EXPECT_FALSE(ok13);
  EXPECT_FALSE(gate.isHolding());
}

TEST(DetourGateErrorCodeTest, PlanSuccessPassesNormally)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  std::vector<Point2D> out;
  bool ok = gate.updateWithErrorCode(0.0, robot, 0, direct, {}, out);
  EXPECT_TRUE(ok);
  EXPECT_FALSE(gate.isHolding());
  EXPECT_EQ(out.size(), 4u);
}

class MutantIgnoreErrorCode : public DetourGateLogic
{
public:
  bool updateWithErrorCode(
    double now,
    const Pose2D & robot_pose,
    int /*planner_error_code*/, // MUTATION: ignore error code completely!
    const std::vector<Point2D> & candidate_path,
    const std::vector<Point2D> & dynamic_bodies,
    std::vector<Point2D> & out_path)
  {
    out_path = update(now, robot_pose, candidate_path, dynamic_bodies);
    return true;
  }
};

TEST(DetourGateMutationTest, MutantIgnoreErrorCodeFailsStaticFailureRequirement)
{
  DetourGateLogic real_gate;
  MutantIgnoreErrorCode mutant_gate;

  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> direct = {{0.0, 0.0}, {1.0, 0.0}, {2.0, 0.0}, {3.0, 0.0}};
  real_gate.setHeldPath(direct);
  mutant_gate.setHeldPath(direct);

  std::vector<Point2D> out_real, out_mutant;
  // Blocked by static obstacle -> planner fails with code 101
  bool real_ok = real_gate.updateWithErrorCode(0.0, robot, 101, direct, {}, out_real);
  bool mutant_ok = mutant_gate.updateWithErrorCode(0.0, robot, 101, direct, {}, out_mutant);

  // Real gate correctly detects static failure and returns false to trigger recovery
  EXPECT_FALSE(real_ok);

  // Mutant ignores error code and wrongly returns true, masking the static obstacle failure!
  EXPECT_TRUE(mutant_ok);
}

TEST(DetourGateTest, HoldSustainedWhenBodyTurnsCornerAtGoal)
{
  DetourGateLogic gate;
  Pose2D robot{0.0, 0.0, 0.0};
  std::vector<Point2D> cand_direct = {{0.0, 0.0}, {2.0, 0.0}, {5.0, 0.0}};
  std::vector<Point2D> cand_detour;
  for (int i = 0; i <= 90; ++i) cand_detour.push_back({0.0, static_cast<double>(i)});

  gate.update(0.0, robot, cand_direct, {});

  // Dynamic body appears at (3.5, 0.0), starts hold
  gate.update(1.0, robot, cand_detour, {{3.5, 0.0}});
  EXPECT_TRUE(gate.isHolding());

  // At t=10.0, body reaches goal corner at (5.0, 0.0)
  gate.update(10.0, robot, cand_detour, {{5.0, 0.0}});
  EXPECT_TRUE(gate.isHolding());

  // At t=13.0 (12s elapsed, stationary timeout would trigger if speed were 0),
  // body moves beyond goal to (5.0, 0.60) within 0.765m corridor at 0.35 m/s
  // In 1D along path, progress is clamped at 5.0m, but 2D speed is 0.35 m/s moving away!
  auto res = gate.update(13.0, robot, cand_detour, {{5.0, 0.60}});
  EXPECT_TRUE(gate.isHolding());
  EXPECT_EQ(res.size(), 3u);
}


