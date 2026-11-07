#!/usr/bin/env python3
import pathlib,subprocess,tempfile
root=pathlib.Path(__file__).resolve().parents[3]
s=(root/'src/adam_corridor_controller/src/predictive_critic.cpp').read_text();a=s.index('  bool far_cruise=');b=s.index('  // One deadline',a);snippet=s[a:b]
fixture=r'''
#include <array>
#include <vector>
#include <cassert>
#include "adam_corridor_controller/predictive_gap.hpp"
std::array<bool,2> run(bool passing,bool veto,int commits,bool valid,double front=4.7,bool extra_near=false,double yaw0=0.,double gx=10.){
 std::vector<int> commits_(commits);
 std::vector<bool> preferred_valid{valid};
 std::vector<std::array<double,5>> tracks{{front,0.,-.5,0.,0.}};
 if(extra_near)tracks.push_back({1.2,0.,0.,0.,0.});
 const bool crossing_veto=veto;
 const double rx=0.,ry=0.,path_tx=1.,path_ty=0.,age=0.,preferred_=.5,radius_=.3,gy=0.;
 const size_t steps=48;
 struct {double model_dt=.05;} data;
SNIPPET
 return {far_cruise,cruise_active};
}
int main(){
 auto r=run(false,false,0,false);assert(r[0]&&r[1]);
 r=run(false,false,1,false);assert(!r[0]&&!r[1]);
 r=run(false,false,0,true);assert(!r[0]&&!r[1]);
 r=run(false,false,0,false,1.2);assert(!r[0]&&!r[1]);
 r=run(false,false,0,false,4.7,true);assert(!r[0]&&!r[1]);
 r=run(false,true,0,false);assert(!r[1]);
 r=run(false,false,0,false,4.7,false,1.);assert(!r[1]);
 r=run(false,false,0,false,4.7,false,0.,1.);assert(!r[1]);
 r=run(true,false,1,true);assert(!r[0]&&r[1]);
 r=run(true,true,1,true);assert(!r[1]);
}
'''.replace('SNIPPET',snippet)
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);(p/'check.cpp').write_text(fixture)
 subprocess.run(['g++','-std=c++17','-I'+str(root/'src/adam_corridor_controller/include'),str(p/'check.cpp'),'-o',str(p/'check')],check=True)
 subprocess.run([str(p/'check')],check=True)
print('FAR_CRUISE_PRODUCTION_GATE_PASS')
