**Verdict: REJECT as written. APPROVE with one ordering fix.**

**Blocker:** `prepare()` ends with `last=now`. If `settleAnchor` runs after `prepare` or `touch`, `dt` is always 0 and `a=0`, so the anchor never moves. It must run **before `prepare`**, while `last` still holds the previous score time.

**Math check:**
- `a=1-exp(-dt/τ)` composes exactly. Two steps of 0.05 equal one step of 0.1, so the result is independent of the ROS rate.
- Residual bias is .16·e^(-t/.5): **.022 at 1 s** (not .03), .0029 at 2 s. The claim holds either way.
- The 0.5 s clamp never binds in practice, because TTL 0.6 clears stale state first.
- Running before `prepare` is safe in every reset case:
  - **Rewind:** `dt` clamps to 0, so no update; then `prepare` clears.
  - **Goal change or TTL:** the anchor updates, then `prepare` clears it, so the update is discarded.
  - **Non-finite `now`:** `dt>0` is false, so no update.

**Safety check:**
- The side is never touched, so no flip is possible.
- Live probe, gap, critical and veto terms are unchanged.
- The frozen probe shifts by at most the bias (.16), and the live probe still vetoes.
- Near freeze uses `front` on the frozen axis. A person who reverses back past 2 m resumes settling, which is acceptable because they are far.

```cpp
// in PassingState, after touch():
 // Settle the route-reference anchor toward the live body line while the
 // person is far; freeze it once close. Guidance only, never perception/gap.
 // Must run BEFORE prepare(): prepare() overwrites last.
 // ponytail: fixed 2m freeze and .5s tau; tune only from runtime evidence.
 void settleAnchor(double px,double py,double now,double front){
  const double dt=std::clamp(now-last,0.,.5);
  if(!(front>2.)||!(dt>0.))return;
  anchor+=(1.-std::exp(-dt/.5))*(-sr*px+cr*py-anchor);
 }
```

```cpp
// critic, replace the prepare line:
   if(matched){
    matched->settleAnchor(px,py,now,matched->cr*(px-rx)+matched->sr*(py-ry));
    if(!matched->prepare(now,gx,gy,false,ttl_,gyaw))matched=nullptr;
   }
```

`test_settle_anchor.cpp`:
```cpp
#include <cassert>
#include <cmath>
#include "adam_corridor_controller/predictive_gap.hpp"
using adam_corridor_controller::PassingState;
static PassingState mk(){PassingState s;s.commit(1.,.8,0.,0.,-.68,0.,0.,0.,1.,0.,10.,0.);return s;} // axis x, anchor=-.68
int main(){
 {auto s=mk();double t=0;for(int i=0;i<20;++i){t+=.05;s.settleAnchor(0.,-.52,t,4.);s.touch(0.,-.52,0.,0.,t);}
  assert(std::abs(std::abs(s.anchor+.52)-.16*std::exp(-2.))<1e-9);              // 1s: .022
  for(int i=0;i<20;++i){t+=.05;s.settleAnchor(0.,-.52,t,4.);s.touch(0.,-.52,0.,0.,t);}
  assert(std::abs(s.anchor+.52)<.003);}                                          // 2s
 {auto s=mk();s.settleAnchor(0.,-.52,.05,1.9);assert(s.anchor==-.68);}           // near freezes
 {auto s=mk();s.settleAnchor(0.,-.52,-.1,4.);assert(s.anchor==-.68);}            // rewind no update
 {auto s=mk();s.settleAnchor(0.,-.52,NAN,4.);assert(s.anchor==-.68);}            // non-finite
 {auto a=mk(),b=mk();a.settleAnchor(0.,-.52,.1,4.);
  b.settleAnchor(0.,-.52,.05,4.);b.touch(0.,-.52,0.,0.,.05);b.settleAnchor(0.,-.52,.1,4.);
  assert(std::abs(a.anchor-b.anchor)<1e-12);}                                    // rate-independent
 {auto s=mk();s.settleAnchor(0.,-.52,.05,4.);const double k=s.anchor;
  s.commit(1.,.75,0.,0.,-.52,0.,0.,.05,1.,0.,10.,0.);assert(s.anchor==k);}       // replan keeps anchor
 {auto s=mk();s.prepare(.05,10.,0.,false,.6);s.settleAnchor(0.,-.52,.05,4.);
  assert(s.anchor==-.68);}                                                       // documents order bug
}
```

Skipped: hysteresis around 2 m. Add it if logs show `front` oscillating across 2 m with anchor jumps.