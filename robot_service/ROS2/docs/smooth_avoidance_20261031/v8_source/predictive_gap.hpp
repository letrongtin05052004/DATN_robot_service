#pragma once
#include <algorithm>
#include <cmath>
namespace adam_corridor_controller {
inline double predictedGap(double rx,double ry,double yaw,double px,double py,double vx,double vy,double t,double person_radius=.30){
 const double dx=px+vx*t-rx,dy=py+vy*t-ry,c=std::cos(yaw),s=std::sin(yaw);
 const double x=std::abs(c*dx+s*dy),y=std::abs(-s*dx+c*dy);
 return std::hypot(std::max(x-.27,0.),std::max(y-.26,0.))-person_radius;
}
inline double predictivePenalty(double gap,double preferred=.70,double critical=.10){
 if(gap<critical)return 10000.+1000.*(critical-gap);
 const double x=std::max(0.,(preferred-gap)/preferred);return x*x;
}
}
