**Verdicts**

| Item | Verdict | Numbers |
|---|---|---|
| target `.40` @ weight `100` | REJECT | Δ(cap vs v=.2) 23.4 vs old 18.4. Still inside native soft band 12..40, so it can lose argmin. Likely min stays <.3. |
| target `.40` @ weight `200` | APPROVE (single step) | Δ 46.9, beats native soft max 40. Stop costs 200, which is 1000× below critical 200k and 5000× below collision 1e6. Constant penalty at cap .35 is 3.125 on every capped candidate, so ranking is unchanged and caps hold. |
| Grid search | REJECT | Use one step only. If min ≥.3 fails at 200/.4, the cause is the dominant cost, not the weight. Dump `terms` before any next step. |
| Veto on raw chord | REJECT | Frame bug. A curved 1.5m chord gives vlat >.18 on a true oncoming body, which sets cruise to 0 for that cycle. |
| Veto on map-cardinal `corridorAxis` | APPROVE | Uses the same classification as passing. All tracks are still scanned. Ambiguous axis or missing TF fails closed. |
| Forcing vmin | REJECT (unchanged) | Stops stay legal and finite. |

**Diff**

```cpp
  // Veto in the same map-cardinal frame as passing classification. Raw chord
  // bends on curved/replanned paths and fakes transverse motion on oncoming.
  // ponytail: snapped 4-way axis; diagonal corridors fail closed (no cruise).
  bool crossing_veto=!axis_frame_ready;
  if(!crossing_veto){
   const auto va=adam_corridor_controller::corridorAxis(-path_tx,-path_ty,map_yaw);
   crossing_veto=(va[0]==0.&&va[1]==0.);
   for(size_t k=0;k<tracks.size()&&!crossing_veto;++k){
    const auto & p=tracks[k];
    crossing_veto=adam_corridor_controller::crossingAhead(
      rx,ry,p[0]+p[2]*age,p[1]+p[3]*age,p[2],p[3],-va[0],-va[1]);
   }
  }
```
```cpp
    cruise_cost=200.*deficit/std::max<size_t>(steps,1);   // was 100.
```
In the cruise target: `.35` → `.40`, finite and clamped as before. Update the comment "A stop pays 100" to 200.

**Regression** (`test/veto_axis_check.cpp`, plain asserts):

```cpp
#include <cassert>
#include "adam_corridor_controller/predictive_gap.hpp"
using namespace adam_corridor_controller;
int main(){
 // diagonal raw path: cardinal ambiguous -> zero axis -> fail closed
 auto a=corridorAxis(-.7,-.7,0.);
 assert(a[0]==0.&&a[1]==0.);
 // curved path snaps forward
 auto c=corridorAxis(-.95,-.32,0.);
 assert(-c[0]==1.&&-c[1]==0.);
 // oncoming vx=-.3, vy noise ±.1 on snapped axis: no veto
 for(double vy:{-.1,0.,.1})assert(!crossingAhead(0,0,1.5,0,-.3,vy,-c[0],-c[1]));
 // real crossing still vetoes
 assert(crossingAhead(0,0,1.5,0,0.,.4,-c[0],-c[1]));
}
```

Note: `corridorAxis` must match the `passingAxis` snap convention. If its signature differs, adapt the call; keep the semantics.

**Retest all, unchanged gates:**
- Clearance min ≥ critical .10
- Passing gap .27206
- Crossing scenario (veto must still fire)
- Stop-when-blocked
- Goal approach: cruise off near goal, cap .45
- Telemetry
- New gate: speed min ≥.30 stable

Skipped: diagonal-corridor cruise. Add it when a non-cardinal map axis source exists.