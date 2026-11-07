#pragma once
#include <algorithm>
#include <cmath>
#include <optional>
#include <vector>

namespace adam_corridor_controller
{
struct Point {double x; double y;};
struct Line {double slope; double intercept; double rms; double span;};
struct Corridor {double lateral; double heading; double width;};

// Distance of the intended path from the sensed corridor centerline.
// Points are in the current base frame; ignore points behind/too far ahead.
inline double planDeparture(const std::vector<Point> & path,const Corridor & corridor,
  double horizon=3.5)
{
  const double c=std::cos(corridor.heading),s=std::sin(corridor.heading);
  const double center=corridor.lateral*c;
  double maximum=0.;
  for(const auto & p:path){
    const double forward=c*p.x+s*p.y;
    if(forward<.3 || forward>horizon){continue;}
    maximum=std::max(maximum,std::abs(-s*p.x+c*p.y-center));
  }
  return maximum;
}

inline std::optional<Line> fit(const std::vector<Point> & points)
{
  if (points.size() < 10) {return {};}
  double sx=0,sy=0,sxx=0,sxy=0,lo=100,hi=-100;
  for (const auto & p:points) {
    sx+=p.x;sy+=p.y;sxx+=p.x*p.x;sxy+=p.x*p.y;
    lo=std::min(lo,p.x);hi=std::max(hi,p.x);
  }
  const double count=points.size(), determinant=count*sxx-sx*sx;
  if (determinant < .01 || hi-lo < .7) {return {};}
  const double slope=(count*sxy-sx*sy)/determinant;
  const double intercept=(sy-slope*sx)/count;
  double error=0;
  for (const auto & p:points) {error+=std::pow(p.y-slope*p.x-intercept,2);}
  const double rms=std::sqrt(error/count);
  if (rms>.035) {return {};}
  return Line{slope,intercept,rms,hi-lo};
}

inline std::optional<Corridor> estimate(const std::vector<Point> & points)
{
  std::vector<Point> left,right;
  for (const auto & p:points) {
    // Any return in the forward footprint corridor disables centering.
    if (p.x>.15 && p.x<1.8 && std::abs(p.y)<.34) {return {};}
    if (p.x<-.1 || p.x>1.8 || std::abs(p.y)<.4 || std::abs(p.y)>1.7) {continue;}
    (p.y>0?left:right).push_back(p);
  }
  const auto l=fit(left),r=fit(right);
  if (!l || !r || std::abs(l->slope-r->slope)>.06) {return {};}
  const double slope=(l->slope+r->slope)/2;
  const double heading=std::atan(slope);
  const double width=(l->intercept-r->intercept)/std::sqrt(1+slope*slope);
  if (width<1.1 || width>2.7 || std::abs(heading)>.25) {return {};}
  return Corridor{(l->intercept+r->intercept)/2,heading,width};
}
}  // namespace adam_corridor_controller
