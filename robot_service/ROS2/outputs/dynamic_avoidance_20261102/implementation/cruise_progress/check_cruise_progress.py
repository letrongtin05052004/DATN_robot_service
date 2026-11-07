"""Compile the ACTUAL idle branch; test progress-along-path cruise. Run from the package root (cwd has src/...)."""
from pathlib import Path
import subprocess,tempfile,sys
root=Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()
src=(root/'src/adam_corridor_controller/src/predictive_critic.cpp').read_text()
idle=src[src.index('  if(tracks.empty()||age<-.1||age>ttl_){'):src.index('  const double now=clock_->now().seconds();')]
cpp=r'''
#include <cassert>
#include <cmath>
#include <cstdio>
#include <array>
#include <vector>
#include <limits>
#include <xtensor/xtensor.hpp>
#include "adam_corridor_controller/predictive_gap.hpp"
#define RCLCPP_INFO_THROTTLE(...) ((void)0)
struct Position{double x=0.,y=0.,z=0.;};struct Quaternion{double x=0.,y=0.,z=0.,w=1.;};struct Pose{Position position;Quaternion orientation;};
struct Data{struct{xt::xtensor<float,2> x,y,yaws;}trajectories;struct{xt::xtensor<float,2> vx;struct{Pose pose;}pose;}state;
 struct{xt::xtensor<float,1> x,y;}path;Pose goal;xt::xtensor<float,1> costs;float model_dt=.05f;bool fail_flag=true;};
const size_t B=4,S=48;
Data straight(){Data d;d.trajectories.x=xt::zeros<float>({B,S});d.trajectories.y=d.trajectories.x;d.trajectories.yaws=d.trajectories.x;
 d.state.vx=xt::ones<float>({B,S})*.55f;d.costs=xt::zeros<float>({B});d.goal.position.x=10.;
 d.path.x=xt::zeros<float>({40});d.path.y=d.path.x;for(size_t i=0;i<40;++i)d.path.x(i)=float(i)*.1f;return d;}
struct Harness{std::vector<int> commits_{1};double last_score_time_=0.,ttl_=.6;
 void run(Data & data,const std::vector<std::array<double,5>> & tracks,double age){size_t received=tracks.size();
''' + idle + r'''
 }};
int main(){Harness h;std::vector<std::array<double,5>> e;
 // 1 straight path: aligned free, 45deg veer pays, 90deg pays full, reverse heading pays more (finite)
 auto d=straight();for(size_t i=0;i<S;++i){d.trajectories.yaws(1,i)=M_PI/4;d.trajectories.yaws(2,i)=M_PI/2;d.trajectories.yaws(3,i)=M_PI;}
 h.run(d,e,0.);
 const double c45=200.*std::pow((.55-.55*std::cos(M_PI/4))/.55,2);
 std::printf("aligned=%.4f veer45=%.3f (expect %.3f) veer90=%.3f reverse=%.3f\n",d.costs(0),d.costs(1),c45,d.costs(2),d.costs(3));
 assert(std::abs(d.costs(0))<1e-4);assert(std::abs(d.costs(1)-c45)<1e-2);assert(std::abs(d.costs(2)-200.)<1e-2);
 assert(d.costs(3)>200.&&std::isfinite(d.costs(3)));
 // 2 curved path (left arc r=1.0): a trajectory that FOLLOWS the arc tangent at its travelled arc length is free;
 //   a trajectory holding the initial heading (chord-like) pays.
 d=straight();const double r=1.0;for(size_t i=0;i<40;++i){double a=double(i)*.04;d.path.x(i)=float(r*std::sin(a));d.path.y(i)=float(r*(1-std::cos(a)));}
 for(size_t i=0;i<S;++i){double s=.55*.05*double(i);d.trajectories.yaws(0,i)=float(std::min(s/r,1.56));d.trajectories.yaws(1,i)=0.f;}
 // goal far + heading cos gate: robot yaw 0, chord to point 30 is ~ +0.6 rad -> cos>.7 passes
 h.run(d,e,0.);std::printf("arc follow=%.3f hold_heading=%.3f\n",d.costs(0),d.costs(1));
 assert(d.costs(0)<0.05);assert(d.costs(1)>d.costs(0)+1.);
 // 3 non-finite yaw anywhere -> whole cycle unscored
 d=straight();d.trajectories.yaws(2,47)=NAN;h.run(d,e,0.);for(size_t b=0;b<B;++b)assert(d.costs(b)==0.f);
 // 4 duplicate path points (zero-length segments) are skipped, result unchanged for aligned
 d=straight();d.path.x(5)=d.path.x(4);d.path.x(6)=d.path.x(4);h.run(d,e,0.);assert(std::abs(d.costs(0))<1e-4);
 // 5 fully degenerate path (all points equal) -> unscored
 d=straight();d.path.x.fill(1.f);d.path.y.fill(1.f);h.run(d,e,0.);for(size_t b=0;b<B;++b)assert(d.costs(b)==0.f);
 std::puts("CRUISE_PROGRESS_PASS");}
'''
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/'t.cpp';b=Path(tmp)/'t';p.write_text(cpp)
    subprocess.run(['g++','-std=c++17','-O0','-I',str(root/'src/adam_corridor_controller/include'),str(p),'-o',str(b)],check=True)
    subprocess.run([str(b)],check=True)
