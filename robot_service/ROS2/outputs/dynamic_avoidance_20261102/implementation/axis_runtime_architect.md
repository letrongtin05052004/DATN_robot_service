## Diagnosis: correct

Root cause is `passingAxis` stopped branch. It returns raw 30-point chord `(tx,ty)/n`. During curved Home departure that chord is `(.95,-.32)`, which is 18.6° off true corridor. Acquisition freezes it in `PassingState::cr/sr`, and every later cycle reuses it, so error never self-corrects.

Why stronger overshoot exposed it:
- `passingObservedOvershoot` measures lateral against tilted body line. Along true west lane, tilted-frame lateral drifts ~.32 m per 1 m travelled.
- At `/.10` scale squared ×35, a correct straight south-lane sample pays e.g. .2 m excess, which is 2 units and ~140 cost. Samples hugging tilted line pay 0.
- Old endpoint-only one-sided term never penalized exceeding lane, so wrong frame stayed invisible.
- Wrong axis also skews `side` sign and `side_blocked` probe geometry, which explains `selected=-1` toward y11.025.

Scale `.10`: keep. In correct cardinal frame, lateral is stable along corridor, so .10 is a sensible dive penalty. Wrong frame was the bug, not scale. Gap/critical penalties are untouched, so safety is not weakened.

## Patch

```diff
--- a/src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp
+++ b/src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp
@@
-// A stopped body has no usable velocity axis. Use the reference path tangent
-// instead of the ego yaw while MPPI is mid-turn.
+// A stopped body has no usable velocity axis. Use the planned chord snapped to
+// the dominant map cardinal: a raw chord from a curved departure is diagonal and
+// gets frozen by the commit. Ambiguous (<2:1) chord returns zero: no preference.
+// ponytail: assumes axis-aligned map corridors; add map-derived corridor
+// heading if non-cardinal corridors appear.
 inline std::array<double,2> passingAxis(double vx,double vy,double map_yaw,double tx,double ty){
  if(std::hypot(vx,vy)>=.15)return corridorAxis(vx,vy,map_yaw);
- const double n=std::hypot(tx,ty);
- if(n<1e-6)return {0.,0.};
- // data.path points toward the goal: the fallback is the FORWARD tangent.
- // A negative tangent would make the heading preference favor reversing.
- return {tx/n,ty/n};
+ // corridorAxis negates (oncoming convention); -t yields the FORWARD cardinal.
+ // A reversed axis would make the heading preference favor reversing.
+ return corridorAxis(-tx,-ty,map_yaw);
 }
--- a/src/adam_corridor_controller/src/predictive_critic.cpp
+++ b/src/adam_corridor_controller/src/predictive_critic.cpp
@@
   auto corridor_axis=[&](const std::array<double,5> & p){
-   if(std::hypot(p[2],p[3])>=.15&&!axis_frame_ready)return std::array<double,2>{0.,0.};
+   // Both branches snap in the map frame now; no frame, no passing axis.
+   if(!axis_frame_ready)return std::array<double,2>{0.,0.};
    auto axis=adam_corridor_controller::passingAxis(p[2],p[3],map_yaw,path_tx,path_ty);
```

Moving algorithm, crossing gate (moving only), stopped-ahead `passingCorridor`, and commit freeze are unchanged. Existing tests still pass: `(1,0)` and `(0,1)` chords snap to themselves.

## Tests

```cpp
TEST(PassingAxis,StoppedChordSnapsToMapCardinal){
 // Round9: odom<-map yaw ~-3.14, curved departure chord (.95,-.32).
 auto a=passingAxis(.05,.02,-3.140,.95,-.32);
 EXPECT_NEAR(a[0],1.,1e-2);EXPECT_NEAR(std::abs(a[1]),0.,1e-2);
 // Forward, not reversed: positive along the chord.
 EXPECT_GT(a[0]*.95+a[1]*-.32,.9);
 // Snapped axis still passes acquisition alignment with the chord.
 EXPECT_TRUE(passingAxisAligned(a[0],a[1],.95,-.32));
 // Rotated map frames: chord snaps to rotated cardinal.
 for(double m:{0.,.22,1.1,-2.92}){
  const double c=std::cos(m),s=std::sin(m);
  auto b=passingAxis(0.,0.,m,c+.3*-s,s+.3*c);
  EXPECT_NEAR(b[0],c,1e-8);EXPECT_NEAR(b[1],s,1e-8);
 }
}
TEST(PassingAxis,AmbiguousStoppedChordGivesNoAxis){
 auto d=passingAxis(0.,0.,0.,1.,1.);
 EXPECT_DOUBLE_EQ(d[0],0.);EXPECT_DOUBLE_EQ(d[1],0.);
 auto z=passingAxis(0.,0.,0.,0.,0.);
 EXPECT_DOUBLE_EQ(z[0],0.);EXPECT_DOUBLE_EQ(z[1],0.);
}
TEST(PassingOvershoot,CardinalAxisKeepsStraightLaneFree){
 // Straight lane .80 south of a stopped body: 0 overshoot along whole lane on
 // the cardinal axis; the old diagonal axis charged the same path heavily.
 for(double x:{-1.,0.,1.})EXPECT_DOUBLE_EQ(passingObservedOvershoot(x,.80,1.,0.,1.,.80),0.);
 const double n=std::hypot(.95,-.32);
 EXPECT_GT(passingObservedOvershoot(1.,.80,.95/n,-.32/n,1.,.80),2.);
}
```

Skipped: migrating already-frozen bad commits. They die by TTL or goal change. Add a migration only if hot-reload without restart is needed.