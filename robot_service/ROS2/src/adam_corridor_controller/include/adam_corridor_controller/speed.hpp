#pragma once
#include <algorithm>
#include <cmath>

namespace adam_corridor_controller
{
// Ceiling only: preserve slower RPP commands for safety and goal approach.
inline double speedCeiling(double linear, double angular, bool avoiding = false)
{
  if (linear <= .03) {return linear;}
  const double curvature = std::abs(angular / linear);
  const double ceiling = curvature > .15 ?
    std::clamp(std::sqrt(.18 / curvature), .30, .50) : (avoiding ? .50 : .60);
  return std::min(linear, avoiding ? std::min(ceiling, .50) : ceiling);
}
}
