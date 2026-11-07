"""Bitwise default helper comparison against exact prechange source snapshot."""
from pathlib import Path
import subprocess,tempfile
root=Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation'
old=(out/'static_cruise_before.hpp').read_text();old=old[old.index('inline double cruiseDeficitSq('):old.index('// Cruise stays off')]
cpp='''#include <cassert>
#include <cstring>
#include <limits>
#include "adam_corridor_controller/predictive_gap.hpp"
namespace legacy {\n'''+old+'''}
bool same(double a,double b){return std::memcmp(&a,&b,sizeof(a))==0;}
int main(){
 for(int i=-1000;i<=1000;++i){
  const double v=i*.003;
  assert(same(legacy::cruiseDeficitSq(v),adam_corridor_controller::cruiseDeficitSq(v)));
  for(size_t steps:{size_t(0),size_t(1),size_t(2),size_t(5),size_t(48)})
   for(double dt:{-.05,0.,.05,.1,1e-300}){
    auto speed=[&](size_t k){return v+.001*k;};
    assert(same(legacy::cruiseCost(steps,dt,speed),adam_corridor_controller::cruiseCost(steps,dt,speed)));
   }
 }
 for(double v:{std::numeric_limits<double>::quiet_NaN(),std::numeric_limits<double>::infinity(),-std::numeric_limits<double>::infinity()}){
  assert(same(legacy::cruiseDeficitSq(v),adam_corridor_controller::cruiseDeficitSq(v)));
  auto speed=[&](size_t){return v;};assert(same(legacy::cruiseCost(48,.05,speed),adam_corridor_controller::cruiseCost(48,.05,speed)));
 }
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'default.cpp';binary=Path(tmp)/'default';p.write_text(cpp)
 subprocess.run(['g++','-std=c++17','-O2','-I',str(root/'src/adam_corridor_controller/include'),str(p),'-o',str(binary)],check=True)
 subprocess.run([str(binary)],check=True)
print('STATIC_CRUISE_DEFAULT_BITWISE_PASS: 2001 speeds, 5 horizons, 5 dt, nonfinite speeds')
