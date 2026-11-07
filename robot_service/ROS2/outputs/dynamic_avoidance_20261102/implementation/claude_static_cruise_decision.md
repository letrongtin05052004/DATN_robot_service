**Verdict: APPROVE** as one bounded trial. Source supports it. Idle branch returns before any speed objective, so static cruise is currently unscored. The `cruiseCost` helper is finite, signed, and window-capped. Native `1e9` collision still dominates the `200` cap, so there is no bypass.

Caveats:
- `cruiseActive` requires `passing==true`. In the idle branch pass `true` explicitly, because no tracks means the path is free. Do not change the helper.
- Startup alignment gate (`cos>.7`) keeps it off during the initial turn. Known `.98` drift gate stays off, so this may not fix the slow start. It is not a complete fix.
- If `vx_max<.55`, the deficit never reaches zero. That is a uniform shift, but stronger acceleration pressure. Check the param.

Diff, `predictive_gap.hpp`:

```cpp
inline double cruiseDeficitSq(double vx,double target=.40){
 // ponytail: fixed targets (.40 dynamic, .55 static idle, weight 200); parameterize only if cruise speed changes.
 if(!std::isfinite(vx)||!(target>0.))return 1.;
 const double x=std::max(0.,(target-vx)/target);
 return x*x;
}
template<class SpeedAt>
inline double cruiseCost(std::size_t steps,double dt,SpeedAt speed,double target=.40){
 if(steps<2||!(dt>0.)||!std::isfinite(dt))return 0.;
 const double window=std::min(static_cast<double>(steps-1),std::ceil(1./dt));
 const std::size_t end=1+static_cast<std::size_t>(window);
 double sum=0.;
 for(std::size_t i=1;i<end;++i)sum+=cruiseDeficitSq(speed(i),target);
 return 200.*sum/static_cast<double>(end-1);
}
```

Critic idle branch, replacing the bare return:

```cpp
 if(tracks.empty()||age<-.1||age>ttl_){
  commits_.clear();last_score_time_=-1e9;
  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM predict idle: received=%zu tracks=%zu age=%.3f",received,tracks.size(),age);
  // Static cruise: same helper/weight, target .55, same gates as dynamic. Collision costs untouched.
  const size_t batches=data.trajectories.x.shape(0),steps=data.trajectories.x.shape(1);
  if(steps<2||data.path.x.size()<2)return;
  const size_t b=std::min<size_t>(data.path.x.size()-1,30);
  const double tx=data.path.x(b)-data.path.x(0),ty=data.path.y(b)-data.path.y(0);