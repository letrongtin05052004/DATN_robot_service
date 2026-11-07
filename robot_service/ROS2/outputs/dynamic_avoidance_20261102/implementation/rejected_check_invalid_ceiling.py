#!/usr/bin/env python3
"""Run actual production guidance loop with invalid/valid/expired ceiling contexts."""
import pathlib,subprocess,tempfile
root=pathlib.Path(__file__).resolve().parents[1]
s=(root/'src/adam_corridor_controller/src/predictive_critic.cpp').read_text()
a=s.index('   for(size_t pi=0;pi<tracks.size();++pi){',s.index('double dbg_deficit='))
b=s.index('   const double gap_cost=',a)
loop=s[a:b]
fixture=r"""
#include <array>
#include <vector>
#include <cassert>
#include <cmath>
#include "adam_corridor_controller/predictive_gap.hpp"
struct Tensor { double value; double operator()(size_t,size_t)const{return value;} };
struct Data {struct {Tensor x{0.},y{.75},yaws{1.};}trajectories;};
std::array<double,4> run(bool valid,bool ceiling,bool committed,double front){
 Data data;
 std::vector<std::array<double,5>> tracks{{front,0.,-.3,0.,0.}};
 std::vector<double> preferred_cr{1.},preferred_sr{0.},preferred_sides{1.},preferred_distances{.70},preferred_anchor{0.};
 std::vector<bool> preferred_valid{valid},preferred_ceiling{ceiling},preferred_committed{committed};
 std::vector<size_t> deadline{1};
 const double age=0.,rx=0.,ry=0.,yaw0=0.,radius_=.3,side_weight_=35.,heading_weight_=12.;
 const size_t b=0,steps=4;
 double side_cost=0.,dbg_deficit=0.,dbg_heading=0.,dbg_overshoot=0.;
LOOP
 return {side_cost,dbg_deficit,dbg_heading,dbg_overshoot};
}
int main(){
 auto r=run(false,true,true,2.);
 assert(r[0]>0. && r[1]==0. && r[2]==0. && r[3]>0.);
 r=run(false,false,false,2.);assert(r[0]==0.);
 r=run(false,true,true,-1.);assert(r[0]==0.);
 r=run(true,false,true,2.);assert(r[2]>0. && r[3]>0.);
 auto kept=adam_corridor_controller::reuseCommit(1.,.70,1.,.80,[](double,double){return true;});
 assert(!kept.valid && kept.side==1. && std::abs(kept.distance-.70)<1e-9);
}
""".replace('LOOP',loop)
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);(p/'check.cpp').write_text(fixture)
 subprocess.run(['g++','-std=c++17','-I'+str(root/'src/adam_corridor_controller/include'),str(p/'check.cpp'),'-o',str(p/'check')],check=True)
 subprocess.run([str(p/'check')],check=True)
print('INVALID_CEILING_PRODUCTION_LOOP_PASS')
