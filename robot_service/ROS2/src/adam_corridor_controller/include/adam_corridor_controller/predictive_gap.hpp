#pragma once
#include <algorithm>
#include <cmath>
#include <array>
#include <cstddef>
namespace adam_corridor_controller {
// Encounter deadline: step where the observed body line closes to the .67m gap
// at the current closing speed. Scoring the lane deficit here instead of at the
// horizon end stops a receding horizon from postponing the lane change every
// cycle. front/ego/body are along the frozen forward axis; a slow or reversing
// ego falls back to the .30 m/s floor so crawling cannot buy extra time.
// ponytail: the early lane checkpoint is capped at a fixed 1.0s, bounded by the
// actual encounter; the ceiling has finite cost but no physical guarantee, so
// upgrade only from runtime evidence.
inline std::size_t deadlineIndex(double front,double ego,double body,double dt,std::size_t steps){
 if(steps<1||!(dt>0.))return 0;
 const double closing=std::max(.30,ego)+std::max(0.,-body);
 const double upper=std::max(.30,std::min(1.,static_cast<double>(steps)*dt));
 const double time=std::clamp((front-.67)/closing,.30,upper);
 const long k=std::lround(time/dt)-1;
 return static_cast<std::size_t>(std::clamp<long>(k,0,static_cast<long>(steps)-1));
}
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
inline std::array<double,2> routeAxis(double tx,double ty,double map_yaw){
 if(std::hypot(tx,ty)<1e-6)return {0.,0.};
 return corridorAxis(-tx,-ty,map_yaw);
}
// A stopped body has no usable velocity axis. Use the reference path tangent
// instead of the ego yaw while MPPI is mid-turn.
inline std::array<double,2> passingAxis(double vx,double vy,double map_yaw,double tx,double ty){
 if(std::hypot(vx,vy)>=.15)return corridorAxis(vx,vy,map_yaw);
 const double n=std::hypot(tx,ty);
 if(n<1e-6)return {0.,0.};
 // A stopped body keeps the map corridor cardinal, not the raw curved-start
 // chord, which would freeze a tilted axis for the whole encounter.
 // corridorAxis negates its input, so the negative tangent yields the FORWARD
 // cardinal; an ambiguous 1:1 chord returns zero and acquires no preference.
 // ponytail: axis-aligned map cardinal only; derive the heading from the map
 // path direction when corridors may run at arbitrary angles.
 return corridorAxis(-tx,-ty,map_yaw);
}
// Acquisition only: a crossing body's axis is perpendicular to the planned
// corridor and must keep gap cost only, so require rough alignment with the
// planned path chord before preferring a passing side.
inline bool passingAxisAligned(double ax,double ay,double tx,double ty){
 const double na=std::hypot(ax,ay),nt=std::hypot(tx,ty);
 if(na<1e-6||nt<1e-6)return false;
 return (ax*tx+ay*ty)/(na*nt)>=.7;
}
inline bool commitAxisValid(double cr,double sr,double route_x,double route_y){
 const double na=std::hypot(cr,sr),nr=std::hypot(route_x,route_y);
 if(na<1e-6)return false;
 if(nr<1e-6)return true;
 return (std::abs(cr*route_x+sr*route_y)/(na*nr))>=.7;
}
inline double passingSide(double robot_lat,double path_lat){
 if(std::abs(robot_lat)>=0.15)return robot_lat>=0.?1.:-1.;
 if(std::abs(path_lat)>0.10)return path_lat>=0.?1.:-1.;
 return robot_lat>=0.?1.:-1.;
}
template<class CostLookup>
inline bool laneProbeBlocked(double rx,double ry,double bx,double by,double cr,double sr,
                             double sign,double distance,CostLookup && lookup){
 if(cr==0.&&sr==0.)return true;
 for(double shift_val:{0.0,(bx-rx)*cr+(by-ry)*sr-1.0}){
  const bool is_body=(shift_val==0.0);
  const double max_lat=distance+0.28;
  for(double along:{-.30,0.,.30}){
   // Raycast scan along the lateral ray from near body (0.15m) to outer footprint edge (distance + 0.28m)
   // with 0.04m step to catch thin obstacles (e.g. 0.15m walls) between body and passing lane.
   for(double lat=0.15;lat<=max_lat+1e-4;lat+=0.04){
    double x=bx-shift_val*cr+along*cr-sr*(sign*lat);
    double y=by-shift_val*sr+along*sr+cr*(sign*lat);
    auto res=lookup(x,y);
    const bool inside=res.first;
    const uint8_t cost=res.second;
    if(is_body){
     if(inside&&cost>=253)return true;
    } else {
     if(!inside||cost>=253)return true;
    }
   }
   for(double lat:{distance-0.28,distance,distance+0.28}){
    if(lat<0.15){
     double x=bx-shift_val*cr+along*cr-sr*(sign*lat);
     double y=by-shift_val*sr+along*sr+cr*(sign*lat);
     auto res=lookup(x,y);
     if(is_body?(res.first&&res.second>=253):(!res.first||res.second>=253))return true;
    }
   }
  }
 }
 return false;
}
// Same gate as oncomingCorridor, but a stopped body stays a passing subject
// while it is ahead. Behind bodies still never pull the robot back.
// committed skips the speed branch: a matched passing subject must not toggle
// gates as its speed noise crosses .15 m/s mid-encounter.
inline bool passingCorridor(double rx,double ry,double px,double py,double vx,double vy,double cr,double sr,double ego_yaw,double person_radius=.30,bool committed=false){
 if(!committed&&std::hypot(vx,vy)>=.15)return oncomingCorridor(rx,ry,px,py,vx,vy,cr,sr,ego_yaw,person_radius);
 // Stopped axis is the forward path tangent, so ahead means front>0.
 // No ego yaw here; a mid-turn yaw must not drop the passing subject.
 const double front=cr*(px-rx)+sr*(py-ry);
 const double offset=-sr*(rx-px)+cr*(ry-py);
 return front>=-person_radius&&front<=4.5&&std::abs(offset)<=1.1;
}
inline double passingRearMargin(double ego_yaw,double cr,double sr,double person_radius=.30,double clearance_margin=.25,double buffer=.20){
 const double heading=std::cos(ego_yaw)*cr+std::sin(ego_yaw)*sr;
 const double cross=-std::sin(ego_yaw)*sr+std::cos(ego_yaw)*cr;
 const double rear_extent=.27*std::abs(heading)+.265*std::abs(cross);
 return rear_extent+person_radius+clearance_margin+buffer;
}
inline bool passingGuidanceActive(double rx,double ry,double px,double py,double vx,double vy,double cr,double sr,double ego_yaw,double person_radius=.30,bool committed=false,double clearance_margin=.25,double buffer=.20){
 if(!committed)return passingCorridor(rx,ry,px,py,vx,vy,cr,sr,ego_yaw,person_radius,false);
 const double front=cr*(px-rx)+sr*(py-ry);
 const double offset=-sr*(rx-px)+cr*(ry-py);
 const double rear_margin=passingRearMargin(ego_yaw,cr,sr,person_radius,clearance_margin,buffer);
 return front>=-rear_margin&&front<=4.5&&std::abs(offset)<=1.1;
}
// Cruise safety: a body with real transverse motion ahead can cut in even when
// another preferred subject already owns the passing commit, so any such track
// vetoes cruise. Front/lateral window mirrors the passing corridor, measured in
// the path-chord frame. Non-finite inputs or a zero chord never veto.
inline bool crossingAhead(double rx,double ry,double px,double py,double vx,double vy,double tx,double ty){
 if(!std::isfinite(rx)||!std::isfinite(ry)||!std::isfinite(px)||!std::isfinite(py)||
    !std::isfinite(vx)||!std::isfinite(vy)||!std::isfinite(tx)||!std::isfinite(ty))return false;
 const double n=std::hypot(tx,ty);
 if(n<1e-6)return false;
 const double ux=tx/n,uy=ty/n;
 const double front=ux*(px-rx)+uy*(py-ry);
 const double lateral=-uy*(px-rx)+ux*(py-ry);
 const double lateral_velocity=-uy*vx+ux*vy;
 return front>=-.30&&front<=4.5&&std::abs(lateral)<=1.1&&std::abs(lateral_velocity)>.18;
}
inline bool goalChanged(double ax,double ay,double bx,double by,double ayaw=0.,double byaw=0.){
 return std::hypot(ax-bx,ay-by)>.05+1e-9||std::abs(std::remainder(ayaw-byaw,2.*M_PI))>.4;
}
inline bool timeRewound(double previous,double now){return now<previous;}
struct Reuse {double side,distance;bool valid;};
template<class Blocked>
inline Reuse reuseCommit(double committed_side,double committed_distance,double dot,double /*preferred*/,Blocked blocked){
 // Express the physical committed side in the chosen frame and revalidate it.
 // Never flip side and never deepen mid-commit: a transiently blocked
 // footprint probe (raw body jitter pushing a probe into a lethal cell) must
 // not select the opposite side of the person. Shallower lanes on the SAME
 // physical side stay allowed, down to the .70m floor; all blocked yields an
 // invalid preference, and the caller keeps the commit for the next cycle.
 const double kept=dot>0.?committed_side:-committed_side;
 for(double distance=committed_distance;distance>=.70-1e-6;distance-=.05){
  if(!blocked(kept,distance))return {kept,distance,true};
 }
 return {kept,committed_distance,false};
 // ponytail: no opposite-side recovery mid-commit; add only with persistent
 // blocked runtime evidence.
}
struct PassingState {
 double side=0.,distance=0.,cr=0.,sr=0.,anchor=0.;
 double born=0.,x=0.,y=0.,vx=0.,vy=0.,last=-1e9;
 double goal_x=0.,goal_y=0.,goal_yaw=0.;bool goal_seen=false;
 bool valid()const{return side!=0.;}
 void clear(){side=distance=cr=sr=anchor=0.;born=x=y=vx=vy=0.;last=-1e9;goal_x=goal_y=goal_yaw=0.;goal_seen=false;}
 void commit(double p_side,double p_distance,double p_born,double px,double py,double p_vx,double p_vy,
   double now,double p_cr,double p_sr,double gx,double gy,double gyaw=0.){
  // Anchor on the INITIAL commit only; revalidation commits run every cycle
  // and must not follow raw body-line jitter. A new goal clears validity, so
  // the next commit anchors on the new encounter.
  if(!valid())anchor=-p_sr*px+p_cr*py;
  side=p_side;distance=p_distance;born=p_born;x=px;y=py;vx=p_vx;vy=p_vy;last=now;
  cr=p_cr;sr=p_sr;goal_x=gx;goal_y=gy;goal_yaw=gyaw;goal_seen=true;
 }
 void touch(double px,double py,double p_vx,double p_vy,double now){x=px;y=py;vx=p_vx;vy=p_vy;last=now;}
 // Settle the ROUTE REFERENCE anchor while the body is still far: a stopped
 // body's first body line is biased (-.68 vs the .52 later line) and freezing
 // it steers the whole encounter down the wrong side. Converges toward the
 // live lateral projection with a fixed .5s time constant, bounded per step so
 // a single far noisy sample cannot jump the route.
 // Call BEFORE prepare(): prepare() ends the epoch, so a settle after it sees
 // dt=0 and never moves. The helper never resets epochs; prepare keeps that.
 // Only the guidance anchor moves: axis, live body, gap and guards are
 // untouched. Near bodies (front<=2m) are the guidance frame, not a route
 // reference, so they freeze it.
 // ponytail: fixed .5s tau and 2m freeze line; upstream latency-aware settling
 // only if runtime evidence shows a longer perception bias.
 void settleAnchor(double px,double py,double now,double front){
  if(!valid())return;
  if(!std::isfinite(px)||!std::isfinite(py)||!std::isfinite(now)||!std::isfinite(front))return;
  if(front<=2.)return;
  const double dt=std::clamp(now-last,0.,.5);
  if(dt<=0.)return;
  const double alpha=1.-std::exp(-dt/.5);
  anchor+=alpha*(-sr*px+cr*py-anchor);
 }
 // Owns every epoch reset the critic uses: loss, rewind, goal change, TTL.
 // A goal change follows the recorded fixed-frame goal, never the path.
 bool prepare(double now,double gx,double gy,bool lost,double ttl,double gyaw=0.){
  if(lost){clear();return false;}
  if(timeRewound(last,now))clear();
  else if(last>-1e8&&now-last>ttl)clear();
  bool changed=false;
  if(goal_seen)changed=goalChanged(goal_x,goal_y,gx,gy,goal_yaw,gyaw);
  goal_x=gx;goal_y=gy;goal_yaw=gyaw;goal_seen=true;
  if(changed)clear();
  last=now;
  return valid();
 }
 void erase(){clear();}
};
inline bool commitMatches(double born,double px,double py,double vx,double vy,double now,
  double c_born,double c_x,double c_y,double c_vx,double c_vy,double c_last){
 const double dt=now-c_last;
 return std::abs(c_born-born)<.01&&std::hypot(px-c_x-c_vx*dt,py-c_y-c_vy*dt)<.8;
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
// One-sided overshoot past the selected lane, as a normalized excess: metres
// beyond the lane divided by .10 so a .06m dive is .6 units and the squared
// side term is not negligible next to PathFollow. Finite: a sample that dives
// past the lane and returns by the endpoint still pays for the dive.
inline double passingOvershoot(double lateral,double lane=.75){
 // ponytail: fixed .10m scale; parameterize only if width profiles need it.
 return std::max(0.,lateral-lane)/.10;
}
// Overshoot is measured against the observed (age-compensated) body line, not
// against a velocity-extrapolated position: a noisy lateral velocity over the
// horizon would otherwise inflate a valid parallel lane into a big penalty.
inline double passingObservedOvershoot(double dx,double dy,double cr,double sr,double side,double lane=.75){
 return passingOvershoot(side*(-sr*dx+cr*dy),lane);
}
// Freeze the body line's lateral offset for the whole passing commit: raw body
// line noise (-.44 <-> -.52) must not reselect the passing lane between
// cycles. The along-axis projection is unchanged, so only the guidance lateral
// terms read the anchored line.
// ponytail: anchor fixed per commit; recompute only from sustained runtime
// lateral-motion evidence.
inline std::array<double,2> anchoredBody(double px,double py,double cr,double sr,double anchor){
 const double d=-sr*px+cr*py-anchor;
 return {px+sr*d,py-cr*d};
}
// Shortfall below the selected lane, normalized by .25m so a .135m deficit is
// .54 units: squared it rivals PathFollow instead of vanishing. Measured on the
// observed body line so a noisy lateral forecast cannot inflate the shortfall.
inline double passingObservedDeficit(double dx,double dy,double cr,double sr,double side,double lane=.75){
 // ponytail: fixed .25m scale; parameterize only if width profiles need it.
 return std::max(0.,lane-side*(-sr*dx+cr*dy))/.25;
}
// Soft pure-pursuit reference heading: aim from the observed lateral position
// to a lookahead point on the selected lane. The desired heading turns in early
// while the lane deficit is large, is parallel on the lane, and countersteers
// once the robot is past it. Normalized by the .10 rad reference cone so a
// .10 rad error costs 1 (weight 12 -> 12) instead of vanishing.
inline double passingHeadingPenalty(double yaw,double axis_yaw,double lateral,double side,double lane=.75){
 // ponytail: fixed .80m lookahead and .10 rad cone; parameterize only if the
 // corridor width profile changes.
 const double desired=axis_yaw+side*std::atan2(lane-lateral,.80);
 return (1.-std::cos(std::remainder(yaw-desired,2.*M_PI)))/(1.-std::cos(.10));
}
// Finite cruise objective: lane cost alone lets a slow sample keep the short
// horizon gap open, so the robot crawls through the whole encounter. The
// deficit is SIGNED: reversing pays more than standing still. Non-finite speed
// falls back to a full deficit so a bad sample never gets cruise for free.
inline double cruiseDeficitSq(double vx,double target=.40){
 // ponytail: fixed .40 dynamic/.55 static targets, weight 200; parameterize
 // only if cruise targets change.
 if(!std::isfinite(vx)||!std::isfinite(target)||!(target>0.))return 1.;
 const double x=std::max(0.,(target-vx)/target);
 return x*x;
}
// Mean squared deficit over the FIRST SECOND of the horizon only, weight 200.
// Column 0 is the measured current speed, bit-identical for every batch, so
// scoring it would add a constant and is skipped. A full 2.4s mean would let a
// crawling candidate promise acceleration late; the 1s window charges the
// crawl it is doing now. Stops cost 200; reverse costs more. Invalid
// dt/steps/target disables the objective (0).
template<class SpeedAt>
inline double cruiseCost(std::size_t steps,double dt,SpeedAt speed,double target=.40){
 if(steps<2||!(dt>0.)||!std::isfinite(dt)||!std::isfinite(target)||!(target>0.))return 0.;
 // Cap BEFORE the cast: a tiny dt would overflow 1/dt to a huge count.
 const double window=std::min(static_cast<double>(steps-1),std::ceil(1./dt));
 const std::size_t end=1+static_cast<std::size_t>(window);
 double sum=0.;
 for(std::size_t i=1;i<end;++i)sum+=cruiseDeficitSq(speed(i),target);
 return 200.*sum/static_cast<double>(end-1);
}
// Caller enables cruise for passing or static idle only while the goal is
// still far and the robot points down the path chord. Goal approach,
// startup turns, crossing/free-axis bodies and all-blocked cases can stop.
inline bool cruiseActive(bool passing,double goal_dist,double hx,double hy,double tx,double ty){
 const double nh=std::hypot(hx,hy),nt=std::hypot(tx,ty);
 if(!std::isfinite(goal_dist)||!std::isfinite(nh)||!std::isfinite(nt))return false;
 if(!passing||goal_dist<=1.4||nh<1e-6||nt<1e-6)return false;
 return (hx*tx+hy*ty)/(nh*nt)>.7;
}
// Far-start eligibility checks the same CV/footprint gap at native horizon samples.
// ponytail: straight chord at existing .40m/s cruise target; use path arc if curved starts fail.
inline bool conflictBeyondHorizon(double rx,double ry,double tx,double ty,double px,double py,
 double vx,double vy,std::size_t steps,double dt,double preferred,double radius){
 const double n=std::hypot(tx,ty),horizon=static_cast<double>(steps)*dt;
 if(steps==0||!(dt>0.)||!std::isfinite(dt)||!std::isfinite(horizon)||!std::isfinite(n)||n<1e-6)return false;
 for(double v:{rx,ry,px,py,vx,vy,preferred,radius})if(!std::isfinite(v))return false;
 if(preferred<0.||radius<0.)return false;
 const double ux=tx/n,uy=ty/n,yaw=std::atan2(uy,ux);
 for(std::size_t i=0;i<steps;++i){
  const double time=static_cast<double>(i)*dt;
  const double gap=predictedGap(rx+ux*.40*time,ry+uy*.40*time,yaw,px,py,vx,vy,time,radius);
  if(!std::isfinite(gap)||gap<preferred)return false;
 }
 const double gap=predictedGap(rx+ux*.40*horizon,ry+uy*.40*horizon,yaw,px,py,vx,vy,horizon,radius);
 return std::isfinite(gap)&&gap>=preferred;
}


}
