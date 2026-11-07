#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace adam_dynamic_obstacles
{
struct Key {double t;std::array<double,3> p;};
class Trajectory
{
public:
  std::vector<Key> keys;
  void validate(bool loop,double max_speed) const
  {
    if(keys.size()<2 || keys.front().t!=0 || !std::isfinite(max_speed) || max_speed<=0 || max_speed>1.)
      throw std::invalid_argument("invalid route limits");
    for(size_t i=0;i<keys.size();++i){
      const auto & k=keys[i];
      if(!std::isfinite(k.t) || !std::all_of(k.p.begin(),k.p.end(),[](double v){return std::isfinite(v);}))
        throw std::invalid_argument("non-finite route");
      if(i){
        double dt=k.t-keys[i-1].t,d2=0;
        for(size_t j=0;j<3;++j)d2+=std::pow(k.p[j]-keys[i-1].p[j],2);
        if(dt<=0 || std::sqrt(d2)/dt>max_speed+1e-9)throw std::invalid_argument("route timing/speed");
      }
    }
    if(loop && keys.front().p!=keys.back().p)throw std::invalid_argument("loop must close without teleport");
  }
  std::array<double,3> sample(double t,bool loop) const
  {
    if(!std::isfinite(t))throw std::invalid_argument("non-finite time");
    if(loop && t>=0)t=std::fmod(t,keys.back().t);
    if(t<=0)return keys.front().p;
    for(size_t i=1;i<keys.size();++i)if(t<keys[i].t){
      double a=(t-keys[i-1].t)/(keys[i].t-keys[i-1].t);std::array<double,3> result;
      for(size_t j=0;j<3;++j)result[j]=keys[i-1].p[j]+a*(keys[i].p[j]-keys[i-1].p[j]);
      return result;
    }
    return keys.back().p;
  }
};
}
