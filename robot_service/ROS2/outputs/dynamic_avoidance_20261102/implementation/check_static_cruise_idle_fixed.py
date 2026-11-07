"""Compile actual idle branch against real xtensor; no ROS runtime/mock optimizer."""
from pathlib import Path
import subprocess,tempfile
root=Path.cwd();src=(root/'src/adam_corridor_controller/src/predictive_critic.cpp').read_text()
idle=src[src.index('  if(tracks.empty()||age<-.1||age>ttl_){'):src.index('  const double now=clock_->now().seconds();')]
cpp=r'''
#include <cassert>
#include <cmath>
#include <array>
#include <vector>
#include <limits>
#include <xtensor/xtensor.hpp>
#include "adam_corridor_controller/predictive_gap.hpp"
#define RCLCPP_INFO_THROTTLE(...) ((void)0)
struct Position{double x=0.,y=0.,z=0.;};
struct Quaternion{double x=0.,y=0.,z=0.,w=1.;};
struct Pose{Position position;Quaternion orientation;};
struct Data{
 struct{xt::xtensor<float,2> x,y,yaws;}trajectories;
 struct{xt::xtensor<float,2> vx;struct{Pose pose;}pose;}state;
 struct{xt::xtensor<float,1> x,y;}path;
 Pose goal;xt::xtensor<float,1> costs;float model_dt=.05f;bool fail_flag=true;
};
Data make(){
 Data d;d.trajectories.x=xt::zeros<float>({2,48});d.trajectories.y=d.trajectories.x;d.trajectories.yaws=d.trajectories.x;
 d.state.vx=xt::ones<float>({2,48})*.1f;d.costs={7.f,11.f};d.goal.position.x=10.;
 d.path.x=xt::zeros<float>({40});d.path.y=d.path.x;for(size_t i=0;i<40;++i)d.path.x(i)=float(i)*.1f;return d;
}
struct Harness{
 std::vector<int> commits_{1};double last_score_time_=0.,ttl_=.6;
 void run(Data & data,const std::vector<std::array<double,5>> & tracks,double age){size_t received=tracks.size();
''' + idle + r'''
 }
};
int main(){
 Harness h;std::vector<std::array<double,5>> empty,nonempty(1);
 auto d=make();h.run(d,empty,0.);assert(d.costs(0)>7.f&&d.costs(1)>11.f&&d.fail_flag);
 assert(std::abs(d.costs(0)-(7.+200.*std::pow((.55-.1)/.55,2)))<1e-4);
 assert(h.commits_.empty()&&h.last_score_time_==-1e9);
 for(double age:{0.,10.,-.2}){d=make();h.run(d,nonempty,age);assert(d.costs(0)==7.f&&d.costs(1)==11.f);}
 for(double age:{-.2,std::numeric_limits<double>::quiet_NaN()}){d=make();h.run(d,empty,age);assert(d.costs(0)==7.f);}
 d=make();d.state.vx.fill(.55f);h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.state.vx.fill(-.5f);h.run(d,empty,0.);assert(d.costs(0)>207.f);
 d=make();d.goal.position.x=1.4;h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.state.pose.pose.orientation.z=std::sqrt(.5);d.state.pose.pose.orientation.w=std::sqrt(.5);h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.state.pose.pose.orientation.w=0.;h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.state.pose.pose.orientation.x=NAN;h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.state.pose.pose.position.x=NAN;h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.path.x(39)=NAN;h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.path.y.resize({1});h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.state.vx.resize({2,47});h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.trajectories.y.resize({2,47});h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.costs.resize({1});d.costs(0)=7.f;h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.state.vx(0,47)=NAN;h.run(d,empty,0.);assert(d.costs(0)==7.f);
 d=make();d.state.vx(0,1)=-1e30f;h.run(d,empty,0.);assert(d.costs(0)==7.f&&std::isfinite(d.costs(0)));
 for(float dt:{0.f,-1.f,NAN,INFINITY}){d=make();d.model_dt=dt;h.run(d,empty,0.);assert(d.costs(0)==7.f);}
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'idle.cpp';binary=Path(tmp)/'idle';p.write_text(cpp)
 subprocess.run(['g++','-std=c++17','-O0','-I',str(root/'src/adam_corridor_controller/include'),str(p),'-o',str(binary)],check=True)
 subprocess.run([str(binary)],check=True)
print('STATIC_CRUISE_ACTUAL_IDLE_PASS')
