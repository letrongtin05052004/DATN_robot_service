#pragma once
#include <algorithm>
#include <cmath>
#include <array>
namespace adam_corridor_controller {
inline bool oncomingCorridor(double rx,double ry,double px,double py,double vx,double vy,double cr,double sr,double ego_yaw,double person_radius=.30){
 const double front=cr*(px-rx)+sr*(py-ry);
 const double along=cr*vx+sr*vy,lateral=-sr*vx+cr*vy;
 const double offset=-sr*(rx-px)+cr*(ry-py);
 const double heading=std::cos(ego_yaw)*cr+std::sin(ego_yaw)*sr;
 const double cross=-std::cos(ego_yaw)*sr+std::sin(ego_yaw)*cr;
 const double rear_extent=.27*std::abs(heading)+.26*std::abs(cross)+person_radius+.03;
 // A coarse direction check rejects same-direction pedestrians behind ADAM;
 // lateral classification remains corridor-relative throughout the turn.
 return heading>.05 && front>=-rear_extent && front<=4.5 && along<-.12 && std::abs(lateral)<=.18 && std::abs(offset)<=1.1;
}
struct PassingLane {double side,distance;bool available;};
template<class Blocked>
inline PassingLane passingLane(double occupied,double preferred,Blocked blocked){
 // Try shallower lanes on the same side before crossing an oncoming person.
 // The .70m lower bound exceeds .27 robot + .30 person + .10 critical gap.
 for(double side:{occupied,-occupied}){
  for(double distance=preferred;distance>=.70-1e-6;distance-=.05){
   if(!blocked(side,distance))return {side,distance,true};
  }
 }
 return {occupied,preferred,false};
}
inline std::array<double,2> corridorAxis(double vx,double vy,double map_yaw){
 const double c=std::cos(map_yaw),s=std::sin(map_yaw);
 const double mx=c*vx+s*vy,my=-s*vx+c*vy;
 double x=0.,y=0.;
 if(std::abs(mx)>2.*std::abs(my))x=mx>0.?-1.:1.;
 else if(std::abs(my)>2.*std::abs(mx))y=my>0.?-1.:1.;
 return {c*x-s*y,s*x+c*y};
}
inline double predictedGap(double rx,double ry,double yaw,double px,double py,double vx,double vy,double t,double person_radius=.30){
 const double dx=px+vx*t-rx,dy=py+vy*t-ry,c=std::cos(yaw),s=std::sin(yaw);
 const double x=std::abs(c*dx+s*dy),y=std::abs(-s*dx+c*dy);
 return std::hypot(std::max(x-.27,0.),std::max(y-.26,0.))-person_radius;
}
inline double predictivePenalty(double gap,double preferred=.70,double critical=.10){
 if(gap<critical)return 10000.+1000.*(critical-gap);
 const double x=std::max(0.,(preferred-gap)/preferred);return x*x;
}
// Once a passing trajectory has gained lateral space, align it with the
// corridor before the encounter. Without this term a short horizon can keep
// steering into the wall, brake there, and only then turn back to parallel.
// This is a finite preference; physical collision scoring remains independent.
inline double passingHeadingPenalty(double yaw,double axis_yaw,double lateral){
 const double blend=std::clamp((lateral-.45)/.30,0.,1.);
 return blend*(1.-std::cos(yaw-axis_yaw));
}
}
