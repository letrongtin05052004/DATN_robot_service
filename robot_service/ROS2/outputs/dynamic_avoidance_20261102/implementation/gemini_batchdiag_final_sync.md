# Stage A Implementation and Validation Report

## 1. Scope & Ownership
- Edited single owned file: `src/adam_corridor_controller/src/predictive_critic.cpp`.
- Read-only diagnostics only. Zero scoring, threshold, weight, or control changes.
- Preserved existing batch scoring loop, best selection, and term decomposition bit-for-bit.
- Zero changes to CMake, launch, YAML configs, TF lookups, or other packages.

## 2. Changes Summary
- Extended batch loop storage with `struct DiagBatch`:
  - `native_pre`: cumulative preexisting critic cost (`data.costs(b)` before addition).
  - `min_gap_cv`: minimum point gap using existing live linear forecast `p[0]+p[2]*t_step`, `p[1]+p[3]*t_step` across scored trajectory steps (`i+=2`) and all tracks.
  - `min_cv_track`, `min_cv_step`, `min_cv_time`: index, step, and horizon time of minimum point gap.
  - `min_gap_held`: diagnostic counterpart freezing forecast at age-compensated body position (`p[0]+p[2]*age`, `p[1]+p[3]*age`, zero velocity) across same steps and tracks. Never published or scored.
  - `min_vx_1s`: signed minimum forward velocity over valid `data.state.vx(b, i)` window `1..min(steps-1, ceil(1/dt))`. Guarded by finite `dt`, tensor dimensions, and value checks.
  - `vx1`: sampled state velocity at step 1.
  - `valid`: tensor bounds and finite check flag.
- Added 1 Hz aggregate logging:
  - Meta: timestamp, global frame, dt, steps, horizon, tracks count, age, track 0 live velocity and speed, measured state linear and angular speeds, MPPI whole-batch `fail_flag`.
  - Chosen batch diagnostics: batch index, `native_pre`, `vx1`, `min_vx_1s`, `min_gap_cv` (with track, step, time), and `min_gap_held`.
  - Batch aggregation counts: `batches`, `valid`, `invalid`, `vx1_ge_030`, `min1s_ge_030`, `min1s_cv_crit`, `min1s_held_crit`, `screened_cv`, `screened_held`.
  - Explicit semantic labeling: `native_pre < 1e6` labeled `cost-screened`, explicitly marked as NOT safe; native per-batch collision mask explicitly marked as `UNKNOWN`.

## 3. Diff Inspection
```diff
--- a/src/adam_corridor_controller/src/predictive_critic.cpp
+++ b/src/adam_corridor_controller/src/predictive_critic.cpp
@@ -147,15 +147,38 @@ namespace mppi::critics {
   // Debug decomposition only: [native preexisting, gap, deficit, heading,
   // overshoot, cruise]. Values are accumulated separately so score arithmetic
   // order and float rounding stay bit-identical.
+  // Stage A diagnostics: record raw clearance minima, preexisting native cost,
+  // and sampled forward speed profile per batch.
+  struct DiagBatch {
+   double native_pre=0.;
+   double min_gap_cv=1e9;
+   size_t min_cv_track=0;
+   size_t min_cv_step=0;
+   double min_cv_time=0.;
+   double min_gap_held=1e9;
+   double min_vx_1s=0.;
+   double vx1=0.;
+   bool valid=false;
+  };
+  std::vector<DiagBatch> diags(batches);
+  const bool dt_finite=std::isfinite(data.model_dt)&&data.model_dt>0.f;
+  const bool vx_tensor_ok=data.state.vx.dimension()==2&&
+                          data.state.vx.shape(0)>=batches&&
+                          data.state.vx.shape(1)>=steps;
+  const size_t vx_end=(dt_finite&&vx_tensor_ok&&steps>=2)
+    ? 1+static_cast<size_t>(std::min(static_cast<double>(steps-1),std::ceil(1./static_cast<double>(data.model_dt))))
+    : 0;
   std::vector<std::array<double,6>> terms(batches);
   for(size_t b=0;b<batches;++b){
    double maximum=0.,sum=0.;size_t count=0;
+   double b_min_gap_cv=1e9,b_min_gap_held=1e9;
+   size_t b_min_cv_track=0,b_min_cv_step=0;
+   double b_min_cv_time=0.;
    for(size_t i=0;i<steps;i+=2){
     const double x=data.trajectories.x(b,i),y=data.trajectories.y(b,i),yaw=data.trajectories.yaws(b,i);
     double cost=0.;
-    for(const auto & p:tracks){
-     const double gap=adam_corridor_controller::predictedGap(x,y,yaw,p[0],p[1],p[2],p[3],age+(i+1)*data.model_dt,radius_);
+    for(size_t pi=0;pi<tracks.size();++pi){
+     const auto & p=tracks[pi];
+     const double t_step=age+(i+1)*data.model_dt;
+     const double gap=adam_corridor_controller::predictedGap(x,y,yaw,p[0],p[1],p[2],p[3],t_step,radius_);
      cost=std::max(cost,adam_corridor_controller::predictivePenalty(gap,preferred_,critical_));
+     if(gap<b_min_gap_cv){b_min_gap_cv=gap;b_min_cv_track=pi;b_min_cv_step=i;b_min_cv_time=t_step;}
+     const double held_gap=adam_corridor_controller::predictedGap(x,y,yaw,p[0]+p[2]*age,p[1]+p[3]*age,0.,0.,0.,radius_);
+     if(held_gap<b_min_gap_held)b_min_gap_held=held_gap;
     }
     maximum=std::max(maximum,cost);sum+=cost;++count;
    }
@@ -204,9 +227,24 @@ namespace mppi::critics {
    const double cruise_cost=cruise_active
      ? adam_corridor_controller::cruiseCost(steps,data.model_dt,[&](size_t i){return data.state.vx(b,i);})
      : 0.;
+   bool b_vx_valid=dt_finite&&vx_tensor_ok&&(vx_end>1);
+   double b_vx1=0.,b_min_vx_1s=1e9;
+   if(b_vx_valid){
+    const double v1=data.state.vx(b,1);
+    if(std::isfinite(v1)){b_vx1=v1;}else{b_vx_valid=false;}
+    for(size_t i=1;i<vx_end;++i){
+     const double v=data.state.vx(b,i);
+     if(!std::isfinite(v)){b_vx_valid=false;break;}
+     if(v<b_min_vx_1s)b_min_vx_1s=v;
+    }
+   }
+   if(!b_vx_valid){b_vx1=0.;b_min_vx_1s=0.;}
    const double native=data.costs(b);
    terms[b]={native,gap_cost,dbg_deficit,dbg_heading,dbg_overshoot,cruise_cost};
    data.costs(b)+=static_cast<float>(side_cost+gap_cost+cruise_cost);
+   const bool b_valid=b_vx_valid&&std::isfinite(native)&&std::isfinite(b_min_gap_cv)&&std::isfinite(b_min_gap_held);
+   diags[b]={native,b_min_gap_cv,b_min_cv_track,b_min_cv_step,b_min_cv_time,b_min_gap_held,b_min_vx_1s,b_vx1,b_valid};
   }
   size_t best=0;for(size_t b=1;b<batches;++b)if(data.costs(b)<data.costs(best))best=b;
   const size_t mid=steps/2;
@@ -214,6 +252,36 @@ namespace mppi::critics {
   RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM terms valid=%d dk=%zu lane=%.2f native=%.2f gap=%.2f def=%.2f head=%.2f over=%.2f cruise=%d/%.2f total=%.2f",
     preferred_valid[0]?1:0,deadline[0],preferred_distances[0],terms[best][0],terms[best][1],terms[best][2],terms[best][3],terms[best][4],
     cruise_active?1:0,terms[best][5],terms[best][0]+terms[best][1]+terms[best][2]+terms[best][3]+terms[best][4]+terms[best][5]);
+  size_t n_valid=0,n_invalid=0;
+  size_t n_vx1_ge_030=0,n_min1s_ge_030=0;
+  size_t n_min1s_ge_030_gapcv_ge_crit=0,n_min1s_ge_030_gapheld_ge_crit=0;
+  size_t n_cost_screened_cv=0,n_cost_screened_held=0;
+  for(size_t b=0;b<batches;++b){
+   const auto & d=diags[b];
+   if(!d.valid){++n_invalid;continue;}
+   ++n_valid;
+   if(d.vx1>=.30)++n_vx1_ge_030;
+   if(d.min_vx_1s>=.30){
+    ++n_min1s_ge_030;
+    if(d.min_gap_cv>=critical_){
+     ++n_min1s_ge_030_gapcv_ge_crit;
+     if(d.native_pre<1e6)++n_cost_screened_cv;
+    }
+    if(d.min_gap_held>=critical_){
+     ++n_min1s_ge_030_gapheld_ge_crit;
+     if(d.native_pre<1e6)++n_cost_screened_held;
+    }
+   }
+  }
+  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,
+    "ADAM diag meta: now=%.3f frame=%s dt=%.3f steps=%zu horizon=%.2f tracks=%zu age=%.3f track0_v=(%.2f,%.2f;spd=%.2f) meas_spd=(%.2f,%.2f,w=%.2f) fail_flag=%d",
+    now,costmap_ros_->getGlobalFrameID().c_str(),data.model_dt,steps,steps*data.model_dt,
+    tracks.size(),age,tracks[0][2],tracks[0][3],std::hypot(tracks[0][2],tracks[0][3]),
+    data.state.speed.linear.x,data.state.speed.linear.y,data.state.speed.angular.z,data.fail_flag?1:0);
+  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,
+    "ADAM diag chosen: b=%zu native_pre=%.2f vx1=%.2f min_vx_1s=%.2f min_gap_cv=%.3f(pt_min trk=%zu step=%zu t=%.2f) min_gap_held=%.3f(pt_min)",
+    best,diags[best].native_pre,diags[best].vx1,diags[best].min_vx_1s,
+    diags[best].min_gap_cv,diags[best].min_cv_track,diags[best].min_cv_step,diags[best].min_cv_time,
+    diags[best].min_gap_held);
+  RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,
+    "ADAM diag counts: batches=%zu valid=%zu invalid=%zu vx1_ge_030=%zu min1s_ge_030=%zu min1s_cv_crit=%zu min1s_held_crit=%zu screened_cv=%zu screened_held=%zu [screen: min1s>=0.30 & gap>=%.2f & native_pre<1e6; cost-screened NOT safe; native collision mask UNKNOWN]",
+    batches,n_valid,n_invalid,n_vx1_ge_030,n_min1s_ge_030,
+    n_min1s_ge_030_gapcv_ge_crit,n_min1s_ge_030_gapheld_ge_crit,
+    n_cost_screened_cv,n_cost_screened_held,critical_);
   // Do not override CostCritic's physical collision flag or velocity commands.
```

## 4. Verification
- `colcon build adam_corridor_controller` and test runner:
  - 89 tests ran across `test_predictive_gap`, `test_corridor`, `test_prediction_layer`.
  - Result: 89 passed, 0 failed, 0 errors, 0 skipped.
  - Return code: 0.
- Scoring arithmetic invariant:
  - `predictedPenalty` loop arithmetic, sum/maximum accumulation order, and float conversions remain identical.
  - Diagnostic values stored into local batch vectors only; zero diagnostic values feed critic cost or control outputs.
