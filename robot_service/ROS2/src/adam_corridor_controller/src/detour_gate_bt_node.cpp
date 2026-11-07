#include "adam_corridor_controller/detour_gate_bt_node.hpp"

#include "tf2/utils.h"
#include "tf2_geometry_msgs/tf2_geometry_msgs.hpp"
#include "behaviortree_cpp/bt_factory.h"

namespace adam_corridor_controller
{

DetourGateBTNode::DetourGateBTNode(
  const std::string & xml_tag_name,
  const BT::NodeConfiguration & conf)
: BT::ActionNodeBase(xml_tag_name, conf)
{
  config().blackboard->get<rclcpp::Node::SharedPtr>("node", node_);
  config().blackboard->get<std::shared_ptr<tf2_ros::Buffer>>("tf_buffer", tf_buffer_);

  if (node_) {
    callback_group_ = node_->create_callback_group(
      rclcpp::CallbackGroupType::MutuallyExclusive, false);
    callback_group_executor_.add_callback_group(
      callback_group_, node_->get_node_base_interface());

    std::string bodies_topic = "/dynamic_obstacle_bodies";
    getInput("bodies_topic", bodies_topic);

    rclcpp::SubscriptionOptions sub_options;
    sub_options.callback_group = callback_group_;
    bodies_sub_ = node_->create_subscription<nav_msgs::msg::GridCells>(
      bodies_topic, rclcpp::QoS(1),
      [this](nav_msgs::msg::GridCells::SharedPtr msg) {
        std::lock_guard<std::mutex> lock(bodies_mutex_);
        latest_bodies_msg_ = *msg;
      },
      sub_options);
    RCLCPP_INFO(node_->get_logger(), "DetourGate: Initialized and subscribed to %s", bodies_topic.c_str());
  }
}

bool DetourGateBTNode::getRobotPose(const std::string & global_frame, Pose2D & robot_pose)
{
  std::string robot_frame = "base_footprint";
  getInput("robot_frame", robot_frame);
  double transform_tolerance = 0.2;
  getInput("transform_tolerance", transform_tolerance);

  if (tf_buffer_) {
    try {
      auto tf = tf_buffer_->lookupTransform(
        global_frame, robot_frame, tf2::TimePointZero,
        tf2::durationFromSec(transform_tolerance));
      robot_pose.x = tf.transform.translation.x;
      robot_pose.y = tf.transform.translation.y;
      robot_pose.yaw = tf2::getYaw(tf.transform.rotation);
      return true;
    } catch (const tf2::TransformException & ex) {
      if (node_) {
        RCLCPP_WARN_THROTTLE(
          node_->get_logger(), *node_->get_clock(), 2000,
          "DetourGate: TF lookup failed (%s -> %s): %s",
          global_frame.c_str(), robot_frame.c_str(), ex.what());
      }
    }
  }
  return false;
}

BT::NodeStatus DetourGateBTNode::tick()
{
  callback_group_executor_.spin_some();

  if (!initialized_) {
    DetourGateConfig cfg;
    getInput("length_diff_threshold", cfg.length_diff_threshold);
    getInput("length_ratio_threshold", cfg.length_ratio_threshold);
    getInput("body_lateral_threshold", cfg.body_lateral_threshold);
    getInput("body_forward_min", cfg.body_forward_min);
    getInput("body_forward_max", cfg.body_forward_max);
    getInput("max_hold_duration", cfg.max_hold_duration);
    getInput("hard_max_hold_duration", cfg.hard_max_hold_duration);
    getInput("moving_speed_threshold", cfg.moving_speed_threshold);
    getInput("body_lost_grace", cfg.body_lost_grace);
    logic_ = DetourGateLogic(cfg);
    initialized_ = true;
  }

  uint16_t planner_error_code = 0;
  getInput("planner_error_code", planner_error_code);

  nav_msgs::msg::Path cand_path;
  const bool has_cand = getInput("candidate_path", cand_path) && !cand_path.poses.empty();

  if (!has_cand) {
    if (planner_error_code == 0) {
      planner_error_code = 1;
    }
    if (held_path_msg_.poses.empty()) {
      return BT::NodeStatus::FAILURE;
    }
  }

  const std::string ref_frame = has_cand ? cand_path.header.frame_id : held_path_msg_.header.frame_id;

  if (has_cand) {
    // Check goal change
    const auto & cur_goal = cand_path.poses.back().pose.position;
    if (has_last_goal_) {
      const double goal_diff = std::hypot(cur_goal.x - last_goal_.x, cur_goal.y - last_goal_.y);
      if (goal_diff > 0.5) {
        if (node_) {
          RCLCPP_INFO(
            node_->get_logger(),
            "DetourGate: Goal changed (dist=%.2f m), resetting hold state", goal_diff);
        }
        logic_.reset();
      }
    }
    last_goal_ = {cur_goal.x, cur_goal.y};
    has_last_goal_ = true;
  }

  Pose2D robot_pose;
  if (!getRobotPose(ref_frame, robot_pose)) {
    const auto & seed_pos = has_cand ? cand_path.poses.front().pose.position : held_path_msg_.poses.front().pose.position;
    robot_pose.x = seed_pos.x;
    robot_pose.y = seed_pos.y;
    robot_pose.yaw = 0.0;
  }

  std::vector<Point2D> bodies_transformed;
  {
    std::lock_guard<std::mutex> lock(bodies_mutex_);
    if (!latest_bodies_msg_.cells.empty() && tf_buffer_) {
      const double msg_time = rclcpp::Time(latest_bodies_msg_.header.stamp).seconds();
      const double now_time = node_ ? node_->get_clock()->now().seconds() : 0.0;
      // Stale gate: ignore dynamic bodies older than 1.0s
      if (std::abs(now_time - msg_time) < 1.0) {
        if (latest_bodies_msg_.header.frame_id == ref_frame) {
          for (const auto & cell : latest_bodies_msg_.cells) {
            bodies_transformed.push_back({cell.x, cell.y});
          }
        } else {
          try {
            auto tf = tf_buffer_->lookupTransform(
              ref_frame, latest_bodies_msg_.header.frame_id,
              tf2::TimePointZero, tf2::durationFromSec(0.2));
            for (const auto & cell : latest_bodies_msg_.cells) {
              geometry_msgs::msg::Point pt_in, pt_out;
              pt_in.x = cell.x;
              pt_in.y = cell.y;
              pt_in.z = 0.0;
              tf2::doTransform(pt_in, pt_out, tf);
              bodies_transformed.push_back({pt_out.x, pt_out.y});
            }
          } catch (const tf2::TransformException & ex) {
            if (node_) {
              RCLCPP_WARN_THROTTLE(
                node_->get_logger(), *node_->get_clock(), 2000,
                "DetourGate: TF transform of bodies failed (%s -> %s): %s",
                latest_bodies_msg_.header.frame_id.c_str(),
                ref_frame.c_str(), ex.what());
            }
          }
        }
      }
    }
  }

  std::vector<Point2D> cand_pts;
  if (has_cand) {
    cand_pts.reserve(cand_path.poses.size());
    for (const auto & ps : cand_path.poses) {
      cand_pts.push_back({ps.pose.position.x, ps.pose.position.y});
    }
  }

  double now = node_ ? node_->get_clock()->now().seconds() : 0.0;
  const bool was_holding = logic_.isHolding();
  std::vector<Point2D> out_pts;
  bool ok = logic_.updateWithErrorCode(
    now, robot_pose, planner_error_code, cand_pts, bodies_transformed, out_pts);

  if (!ok) {
    if (node_ && planner_error_code != 0) {
      RCLCPP_WARN_THROTTLE(
        node_->get_logger(), *node_->get_clock(), 1000,
        "DetourGate: Planner error (%d) and no dynamic hold -> FAILURE", planner_error_code);
    }
    return BT::NodeStatus::FAILURE;
  }

  const bool is_holding = logic_.isHolding();

  if (node_ && has_cand) {
    double cand_len = 0.0, rem_len = 0.0;
    bool cond_a = logic_.evalConditionA(cand_pts, {robot_pose.x, robot_pose.y}, cand_len, rem_len);
    if (cond_a) {
      RCLCPP_INFO_THROTTLE(
        node_->get_logger(), *node_->get_clock(), 1000,
        "DetourGate: Candidate detour detected: cand_len=%.1f m rem_len=%.1f m, bodies_count=%zu, is_holding=%d",
        cand_len, rem_len, bodies_transformed.size(), is_holding ? 1 : 0);
    }
    if (!was_holding && is_holding) {
      RCLCPP_INFO(
        node_->get_logger(),
        "DetourGate: Detour blocked by dynamic person, HOLDING direct path (cand_len=%.1f m)",
        detourPathLength(cand_pts));
    } else if (was_holding && !is_holding) {
      RCLCPP_INFO(
        node_->get_logger(),
        "DetourGate: Hold RELEASED, accepting path (len=%.1f m)",
        detourPathLength(cand_pts));
    }
  }

  if (is_holding || !has_cand) {
    setOutput("filtered_path", held_path_msg_);
  } else {
    held_path_msg_ = cand_path;
    setOutput("filtered_path", cand_path);
  }

  return BT::NodeStatus::SUCCESS;
}

}  // namespace adam_corridor_controller

BT_REGISTER_NODES(factory)
{
  factory.registerNodeType<adam_corridor_controller::DetourGateBTNode>("DetourGate");
}
