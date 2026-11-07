#ifndef ADAM_CORRIDOR_CONTROLLER__DETOUR_GATE_LOGIC_HPP_
#define ADAM_CORRIDOR_CONTROLLER__DETOUR_GATE_LOGIC_HPP_

#include <vector>
#include <cmath>
#include <algorithm>
#include <limits>
#include <deque>

namespace adam_corridor_controller
{

struct Point2D
{
  double x{0.0};
  double y{0.0};
};

struct Pose2D
{
  double x{0.0};
  double y{0.0};
  double yaw{0.0};
};

inline double detourPointDist(const Point2D & a, const Point2D & b)
{
  return std::hypot(b.x - a.x, b.y - a.y);
}

inline double detourPathLength(const std::vector<Point2D> & path, size_t start_idx = 0)
{
  if (path.size() <= 1 || start_idx >= path.size() - 1) {
    return 0.0;
  }
  double len = 0.0;
  for (size_t i = start_idx; i < path.size() - 1; ++i) {
    len += detourPointDist(path[i], path[i + 1]);
  }
  return len;
}

inline size_t detourClosestPointIndex(const Point2D & p, const std::vector<Point2D> & path)
{
  if (path.empty()) {
    return 0;
  }
  size_t best_idx = 0;
  double min_dist_sq = std::numeric_limits<double>::infinity();
  for (size_t i = 0; i < path.size(); ++i) {
    const double dx = path[i].x - p.x;
    const double dy = path[i].y - p.y;
    const double d_sq = dx * dx + dy * dy;
    if (d_sq < min_dist_sq) {
      min_dist_sq = d_sq;
      best_idx = i;
    }
  }
  return best_idx;
}

inline double detourDistancePointToSegment(const Point2D & p, const Point2D & a, const Point2D & b)
{
  const double ab_x = b.x - a.x;
  const double ab_y = b.y - a.y;
  const double ap_x = p.x - a.x;
  const double ap_y = p.y - a.y;
  const double mag_sq = ab_x * ab_x + ab_y * ab_y;
  if (mag_sq < 1e-6) {
    return std::hypot(ap_x, ap_y);
  }
  const double t = std::clamp((ap_x * ab_x + ap_y * ab_y) / mag_sq, 0.0, 1.0);
  const double proj_x = a.x + t * ab_x;
  const double proj_y = a.y + t * ab_y;
  return std::hypot(p.x - proj_x, p.y - proj_y);
}

inline double detourDistanceToPath(const Point2D & p, const std::vector<Point2D> & path, size_t start_idx = 0)
{
  if (path.empty()) {
    return std::numeric_limits<double>::infinity();
  }
  if (path.size() == 1 || start_idx >= path.size() - 1) {
    return detourPointDist(p, path.back());
  }
  double min_dist = std::numeric_limits<double>::infinity();
  for (size_t i = start_idx; i < path.size() - 1; ++i) {
    const double d = detourDistancePointToSegment(p, path[i], path[i + 1]);
    if (d < min_dist) {
      min_dist = d;
    }
  }
  return min_dist;
}

inline double detourPathProgress(const Point2D & p, const std::vector<Point2D> & path)
{
  if (path.size() < 2) {
    return 0.0;
  }
  size_t best_idx = 0;
  double min_dist_sq = std::numeric_limits<double>::infinity();
  double best_t = 0.0;
  for (size_t i = 0; i < path.size() - 1; ++i) {
    const double ab_x = path[i + 1].x - path[i].x;
    const double ab_y = path[i + 1].y - path[i].y;
    const double ap_x = p.x - path[i].x;
    const double ap_y = p.y - path[i].y;
    const double mag_sq = ab_x * ab_x + ab_y * ab_y;
    double t = 0.0;
    if (mag_sq > 1e-6) {
      t = std::clamp((ap_x * ab_x + ap_y * ab_y) / mag_sq, 0.0, 1.0);
    }
    const double proj_x = path[i].x + t * ab_x;
    const double proj_y = path[i].y + t * ab_y;
    const double d_sq = (p.x - proj_x) * (p.x - proj_x) + (p.y - proj_y) * (p.y - proj_y);
    if (d_sq < min_dist_sq) {
      min_dist_sq = d_sq;
      best_idx = i;
      best_t = t;
    }
  }
  double s = 0.0;
  for (size_t i = 0; i < best_idx; ++i) {
    s += detourPointDist(path[i], path[i + 1]);
  }
  s += best_t * detourPointDist(path[best_idx], path[best_idx + 1]);
  return s;
}

struct DetourGateConfig
{
  double length_diff_threshold{5.0};    // extra > 5m
  double length_ratio_threshold{1.5};   // ratio > 1.5x
  double body_lateral_threshold{0.765}; // within 0.765m of held path
  double body_forward_min{0.0};         // ahead of robot
  double body_forward_max{12.0};        // within 12m ahead of robot (corridor length)
  double max_hold_duration{12.0};       // max hold 12s for stationary body
  double hard_max_hold_duration{60.0};  // hard ceiling 60s
  double body_lost_grace{1.0};          // release if body missing for > 1.0s
  double moving_speed_threshold{0.15};  // moving away threshold >= 0.15 m/s
};

class DetourGateLogic
{
public:
  explicit DetourGateLogic(const DetourGateConfig & config = DetourGateConfig())
  : config_(config)
  {
  }

  void reset()
  {
    is_holding_ = false;
    hold_start_time_ = 0.0;
    last_body_seen_time_ = 0.0;
    held_path_.clear();
    has_prev_body_ = false;
    body_progress_history_.clear();
    body_pos_history_.clear();
    stationary_hold_duration_ = 0.0;
    last_update_time_ = -1.0;
    is_body_moving_away_ = false;
  }

  bool isHolding() const { return is_holding_; }
  double holdStartTime() const { return hold_start_time_; }
  double lastBodySeenTime() const { return last_body_seen_time_; }
  double stationaryHoldDuration() const { return stationary_hold_duration_; }
  bool isBodyMovingAway() const { return is_body_moving_away_; }
  const std::vector<Point2D> & heldPath() const { return held_path_; }
  void setHeldPath(const std::vector<Point2D> & path) { held_path_ = path; }
  bool hasHeldPath() const { return !held_path_.empty(); }

  bool evalConditionA(
    const std::vector<Point2D> & candidate_path,
    const Point2D & robot_pos,
    double & out_cand_len,
    double & out_rem_len) const
  {
    if (held_path_.size() < 2 || candidate_path.size() < 2) {
      out_cand_len = detourPathLength(candidate_path);
      out_rem_len = detourPathLength(held_path_);
      return false;
    }
    out_cand_len = detourPathLength(candidate_path);
    const size_t closest_idx = detourClosestPointIndex(robot_pos, held_path_);
    out_rem_len = detourPathLength(held_path_, closest_idx);
    
    const bool diff_ok = (out_cand_len > out_rem_len + config_.length_diff_threshold);
    const bool ratio_ok = (out_cand_len > config_.length_ratio_threshold * out_rem_len);
    return diff_ok && ratio_ok;
  }

  bool findRelevantBody(
    const Pose2D & robot_pose,
    const std::vector<Point2D> & dynamic_bodies,
    Point2D & out_body) const
  {
    if (held_path_.size() < 2 || dynamic_bodies.empty()) {
      return false;
    }
    const double cos_yaw = std::cos(robot_pose.yaw);
    const double sin_yaw = std::sin(robot_pose.yaw);
    const Point2D r_pt{robot_pose.x, robot_pose.y};
    const size_t r_idx = detourClosestPointIndex(r_pt, held_path_);
    const double s_rob = detourPathProgress(r_pt, held_path_);

    bool found = false;
    double min_fwd = std::numeric_limits<double>::infinity();

    for (const auto & body : dynamic_bodies) {
      const double dx = body.x - robot_pose.x;
      const double dy = body.y - robot_pose.y;
      const double fwd_heading = dx * cos_yaw + dy * sin_yaw;
      const double s_body = detourPathProgress(body, held_path_);
      const double fwd_path = s_body - s_rob;

      const bool is_fwd = (fwd_heading >= config_.body_forward_min && fwd_heading <= config_.body_forward_max) ||
                          (fwd_path >= config_.body_forward_min && fwd_path <= config_.body_forward_max);
      if (!is_fwd) {
        continue;
      }
      const double lat = detourDistanceToPath(body, held_path_, r_idx);
      if (lat <= config_.body_lateral_threshold) {
        const double fwd_metric = (fwd_path >= config_.body_forward_min) ? fwd_path : fwd_heading;
        if (fwd_metric < min_fwd) {
          min_fwd = fwd_metric;
          out_body = body;
          found = true;
        }
      }
    }
    return found;
  }

  bool evalConditionB(
    const Pose2D & robot_pose,
    const std::vector<Point2D> & dynamic_bodies) const
  {
    Point2D dummy;
    return findRelevantBody(robot_pose, dynamic_bodies, dummy);
  }

  std::vector<Point2D> update(
    double now,
    const Pose2D & robot_pose,
    const std::vector<Point2D> & candidate_path,
    const std::vector<Point2D> & dynamic_bodies)
  {
    if (candidate_path.empty()) {
      return held_path_;
    }

    const Point2D r_pos{robot_pose.x, robot_pose.y};
    double cand_len = 0.0, rem_len = 0.0;
    const bool cond_a = evalConditionA(candidate_path, r_pos, cand_len, rem_len);

    Point2D current_body{0.0, 0.0};
    const bool cond_b = findRelevantBody(robot_pose, dynamic_bodies, current_body);

    if (!is_holding_) {
      if (cond_a && cond_b) {
        is_holding_ = true;
        hold_start_time_ = now;
        last_body_seen_time_ = now;
        last_update_time_ = now;
        stationary_hold_duration_ = 0.0;
        has_prev_body_ = true;
        prev_body_pos_ = current_body;
        prev_body_time_ = now;
        body_progress_history_.clear();
        body_pos_history_.clear();
        body_progress_history_.push_back({now, detourPathProgress(current_body, held_path_)});
        body_pos_history_.push_back({now, current_body});
        is_body_moving_away_ = false;
        return held_path_;
      } else {
        held_path_ = candidate_path;
        return candidate_path;
      }
    } else {
      // Currently holding
      if (cond_b) {
        last_body_seen_time_ = now;
        if (!body_progress_history_.empty() && now < body_progress_history_.back().first) {
          body_progress_history_.clear();
          body_pos_history_.clear();
          is_body_moving_away_ = false;
        }
        const double progress = detourPathProgress(current_body, held_path_);
        body_progress_history_.push_back({now, progress});
        body_pos_history_.push_back({now, current_body});
        // Retain the newest reference at least 0.5 s old, including sparse updates.
        while (body_progress_history_.size() > 2 &&
          now - body_progress_history_[1].first >= 0.5 - 1e-9)
        {
          body_progress_history_.pop_front();
          body_pos_history_.pop_front();
        }
        const auto & ref = body_progress_history_.front();
        const auto & ref_pos = body_pos_history_.front();
        const double dt_body = now - ref.first;
        if (dt_body >= 0.5 - 1e-9) {
          const double v_prog = (progress - ref.second) / dt_body;
          const double dist_moved_2d = detourPointDist(current_body, ref_pos.second);
          const double v_2d = dist_moved_2d / dt_body;
          const double cur_dist_from_robot = detourPointDist({robot_pose.x, robot_pose.y}, current_body);
          const double ref_dist_from_robot = detourPointDist({robot_pose.x, robot_pose.y}, ref_pos.second);
          const double v_dist = (cur_dist_from_robot - ref_dist_from_robot) / dt_body;

          is_body_moving_away_ = (v_prog >= config_.moving_speed_threshold) ||
            (v_2d >= config_.moving_speed_threshold && v_dist >= -0.05);
        }
      } else {
        has_prev_body_ = false;
        body_progress_history_.clear();
        body_pos_history_.clear();
        is_body_moving_away_ = false;
      }

      const double dt_step = (last_update_time_ >= 0.0) ? (now - last_update_time_) : 0.0;
      if (dt_step > 0.0) {
        if (!is_body_moving_away_) {
          stationary_hold_duration_ += dt_step;
        }
      }
      last_update_time_ = now;

      const double total_hold_elapsed = now - hold_start_time_;
      const double body_absence = now - last_body_seen_time_;

      const bool exit_cond_a = !cond_a;
      const bool exit_body_lost = (body_absence > config_.body_lost_grace);
      const bool exit_stationary_timeout = (stationary_hold_duration_ > config_.max_hold_duration);
      const bool exit_hard_timeout = (total_hold_elapsed > config_.hard_max_hold_duration);

      if (exit_cond_a || exit_body_lost || exit_stationary_timeout || exit_hard_timeout) {
        reset();
        held_path_ = candidate_path;
        return candidate_path;
      }

      return held_path_;
    }
  }

  bool updateWithErrorCode(
    double now,
    const Pose2D & robot_pose,
    int planner_error_code,
    const std::vector<Point2D> & candidate_path,
    const std::vector<Point2D> & dynamic_bodies,
    std::vector<Point2D> & out_path)
  {
    if (planner_error_code == 0) {
      if (candidate_path.empty()) {
        if (held_path_.empty()) {
          return false;
        }
        out_path = held_path_;
        return true;
      }
      out_path = update(now, robot_pose, candidate_path, dynamic_bodies);
      return true;
    }

    // Planner failed (planner_error_code != 0)
    if (held_path_.empty()) {
      return false;
    }

    // Near-goal arrival check: if robot is already within arrival tolerance of held path end,
    // planner failing because start is on goal should complete successfully.
    const double dist_to_goal = detourPointDist({robot_pose.x, robot_pose.y}, held_path_.back());
    if (dist_to_goal <= 0.25) {
      out_path = held_path_;
      return true;
    }

    Point2D current_body{0.0, 0.0};
    const bool cond_b = findRelevantBody(robot_pose, dynamic_bodies, current_body);
    if (!cond_b) {
      return false;
    }

    if (!is_holding_) {
      is_holding_ = true;
      hold_start_time_ = now;
      last_body_seen_time_ = now;
      last_update_time_ = now;
      stationary_hold_duration_ = 0.0;
      has_prev_body_ = true;
      prev_body_pos_ = current_body;
      prev_body_time_ = now;
      body_progress_history_.clear();
      body_pos_history_.clear();
      body_progress_history_.push_back({now, detourPathProgress(current_body, held_path_)});
      body_pos_history_.push_back({now, current_body});
      is_body_moving_away_ = false;
    } else {
      last_body_seen_time_ = now;
      if (!body_progress_history_.empty() && now < body_progress_history_.back().first) {
        body_progress_history_.clear();
        body_pos_history_.clear();
        is_body_moving_away_ = false;
      }
      const double progress = detourPathProgress(current_body, held_path_);
      body_progress_history_.push_back({now, progress});
      body_pos_history_.push_back({now, current_body});
      while (body_progress_history_.size() > 2 &&
        now - body_progress_history_[1].first >= 0.5 - 1e-9)
      {
        body_progress_history_.pop_front();
        body_pos_history_.pop_front();
      }
      const auto & ref = body_progress_history_.front();
      const auto & ref_pos = body_pos_history_.front();
      const double dt_body = now - ref.first;
      if (dt_body >= 0.5 - 1e-9) {
        const double v_prog = (progress - ref.second) / dt_body;
        const double dist_moved_2d = detourPointDist(current_body, ref_pos.second);
        const double v_2d = dist_moved_2d / dt_body;
        const double cur_dist_from_robot = detourPointDist({robot_pose.x, robot_pose.y}, current_body);
        const double ref_dist_from_robot = detourPointDist({robot_pose.x, robot_pose.y}, ref_pos.second);
        const double v_dist = (cur_dist_from_robot - ref_dist_from_robot) / dt_body;

        is_body_moving_away_ = (v_prog >= config_.moving_speed_threshold) ||
          (v_2d >= config_.moving_speed_threshold && v_dist >= -0.05);
      }

      const double dt_step = (last_update_time_ >= 0.0) ? (now - last_update_time_) : 0.0;
      if (dt_step > 0.0) {
        if (!is_body_moving_away_) {
          stationary_hold_duration_ += dt_step;
        }
      }
      last_update_time_ = now;

      const double total_hold_elapsed = now - hold_start_time_;
      const bool exit_stationary_timeout = (stationary_hold_duration_ > config_.max_hold_duration);
      const bool exit_hard_timeout = (total_hold_elapsed > config_.hard_max_hold_duration);

      if (exit_stationary_timeout || exit_hard_timeout) {
        reset();
        return false;
      }
    }

    out_path = held_path_;
    return true;
  }

private:
  DetourGateConfig config_;
  bool is_holding_{false};
  double hold_start_time_{0.0};
  double last_body_seen_time_{0.0};
  std::vector<Point2D> held_path_;

  bool has_prev_body_{false};
  Point2D prev_body_pos_{0.0, 0.0};
  double prev_body_time_{0.0};
  double stationary_hold_duration_{0.0};
  double last_update_time_{-1.0};
  bool is_body_moving_away_{false};
  std::deque<std::pair<double, double>> body_progress_history_;
  std::deque<std::pair<double, Point2D>> body_pos_history_;
};

}  // namespace adam_corridor_controller

#endif  // ADAM_CORRIDOR_CONTROLLER__DETOUR_GATE_LOGIC_HPP_
