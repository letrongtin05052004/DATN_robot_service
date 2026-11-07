**APPROVE** containment A, with one constraint: the loop starts at `committed_distance` and only descends. It never takes `preferred` and never flips to `-kept`.

```cpp
template<class Blocked>
inline Reuse reuseCommit(double committed_side,double committed_distance,double dot,double /*preferred*/,Blocked blocked){
 // Committed physical side is final for the encounter: retry the committed
 // lane, then shallower lanes on the SAME side only. Never deepen, never cross
 // the body line on a transient blocked probe. All blocked: no preference this
 // cycle, commit kept; native/physical costs handle a genuine block.
 // ponytail: no opposite-side recovery mid-commit; add only with runtime
 // evidence of a persistent same-side block that native replanning can't clear.
 const double kept=dot>0.?committed_side:-committed_side;
 for(double distance=committed_distance;distance>=.70-1e-6;distance-=.05)
  if(!blocked(kept,distance))return {kept,distance,true};
 return {kept,committed_distance,false};
}
```

No critic change needed:
- `!keep.valid` already skips `commit()`.
- `touch()` already ran, so the commit survives with its old side and distance.
- `valid=false` makes the deficit, heading and overshoot terms, the deadline, and cruise all drop out.
- Gap cost and native cost are untouched.
- The `lane changed` WARN becomes dead code. Keep it as a tripwire.

Self-check (`test_reuse.cpp`):

```cpp
#include <cassert>
#include "adam_corridor_controller/predictive_gap.hpp"
using namespace adam_corridor_controller;
int main(){
 // opposite free after commit => invalid, side kept
 auto r=reuseCommit(1.,.75,1.,.80,[](double s,double){return s>0.;});
 assert(!r.valid&&r.side==1.&&r.distance==.75);
 // blocked one cycle, then free => same physical side, same distance
 r=reuseCommit(1.,.75,1.,.80,[](double,double){return false;});
 assert(r.valid&&r.side==1.&&r.distance==.75);
 // dot<0 maps physical side into flipped frame
 r=reuseCommit(1.,.75,-1.,.80,[](double s,double){return s>0.;});
 assert(r.valid&&r.side==-1.);
 r=reuseCommit(1.,.75,-1.,.80,[](double s,double){return s<0.;});
 assert(!r.valid&&r.side==-1.);
 // shallower same side supported; never deeper than committed
 r=reuseCommit(-1.,.80,1.,.80,[](double,double d){return d>.72;});
 assert(r.valid&&r.side==-1.&&r.distance<.72&&r.distance>=.70-1e-6);
 bool deeper=false;
 reuseCommit(1.,.75,1.,.80,[&](double,double d){deeper|=d>.75+1e-9;return true;});
 assert(!deeper);
 // initial acquisition still picks either free side
 auto l=passingLane(1.,.80,[](double s,double){return s>0.;});
 assert(l.available&&l.side==-1.);
}
```

Skipped: opposite-side recovery after commit. Add it only if runtime shows a persistent same-side block that native replanning fails to clear.