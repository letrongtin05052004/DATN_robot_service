# Authoritative mixed-batch mask diagnostic brief

**Diagnostics only; Option B/heading hold and collision-cost trial remain parked.** Corrected principal decision: `claude_mask_corrected_decision.md`; this brief controls implementation where details differ. Preserve every cost, flag, critic order, control path and YAML value. Implementer owns existing predictive_critic.cpp and relevant sections of existing tests/check_batch_diagnostics.py only. Same.so already contains both classes; no new production header/file/channel framework. Respect concurrent edits.

## 1. Native-only mask

Place private diagnostic structs/functions at top of SAME existing predictive_critic.cpp, before Adam and CostDiag declarations. Record current mask keyed by CriticData address, costs storage pointer, batch size, monotonically increasing wrapper invocation seq and sim timestamp. Keep previous Adam observation separately. No extern/forward-declared cross-cpp state. Current controller uses synchronous critic manager; record per CriticData/controller owner, reject cross-owner snapshot. Do not invent Adam expected-seq API: wrapper overwrites/reset record every invocation; Adam synchronously accepts current **unconsumed** matching owner/pointer/size record. Sequence is recorded/latched and consumed, not magically matched against unavailable external sequence. Same sim time can include2 optimizer iterations, so never timestamp-only identity.

In CostDiag score:

- Begin new sequence and invalidate/reset current mask before capture. Preserve separate previous observation.
- Try pre-cost copy as diagnostics only. Allocation/capture failure marks diagnostic unavailable but MUST NOT prevent next step.
- Call `CostCritic::score(data)` EXACTLY ONCE, outside diagnostic exception handler. Native exceptions propagate normally. This remains sole wrapper cost/fail writer.
- If capture succeeded, try classification after parent, catching diagnostic exceptions without modifying parent result. Failure leaves invalid mask/reason. Retain existing fail header/raster and bounded output; include previous observation explicitly labeled previous, with seq,stamp,age,owner and observation eligibility. Never claim last-Adam state from failed native invocation.

Protected `weight_` ALREADY contains configured weight/254. Use **w_n=weight_**, not weight_/254 again. With L=floor(steps/trajectory_point_step_),power1:

`C=collision_cost_*weight_/L`
`F=max(critical_cost_,255)*weight_`
`T=(C+F)/2` (report midpoint; classification uses separated bands).

Current params give C≈492.1259843,F≈23.6220472,T≈257.8740157. Use actual float-valued inputs with appropriate float tolerance, not1e−6 double expectation against already rounded protected weight.

For each native-only delta d=post−pre, tolerance `8*FLT_EPSILON*max(abs(pre),abs(post))+1e−3`: free if −tol<=d<=F+tol; collision if abs(d−C)<=tol; else ambiguous. Require power1,enabled,parent actually scored,valid positive step/L, finite inputs/post/delta, matching dimensions, C−F>4*max_tol and zero ambiguous before valid mask. Nonfinite/large-pre precision or disabled wrapper => invalid diagnostic, never safety/control changes. Include `<limits>` and actual includes needed; no implicit dependency assumptions. Report observed delta ranges; these show consistency, not independent proof of labels.

## 2. Adam read, early return and context

At entry BEFORE disabled/no-track/stale-track/horizon early returns, consume matching current mask or record identity-invalid reason. All exits must update explicit observation status (`disabled`, `no_tracks`, `stale_track`, `short_horizon`, or `scored`) for current seq/time. Thus previous record is **last Adam observation**, not falsely “last successful guided invocation”. For early return, no guidance state was evaluated; context invalid/not_observed, not preferred_valid=false. Compute rank only if meaningful post-critic costs exist; native-free/no-track costs can still be labeled idle critic-stage observation, not active guidance evidence.

At normal end after unchanged custom addition, calculate over valid same-invocation mask: n_coll,n_free,min_coll,min_free, gap=min_coll−min_free,best collision rank (zero-based ties documented). All nonfinite/empty classes explicitly unavailable. Never compute final optimizer mass: these costs are **critic-stage, pre-control-noise, NOT final softmax or executed trajectory**.

Latch actual per-track guidance context on normal scored observation: track count, per-track committed/matched/valid/side/distance and live/anchored reference if already available; no new selection calls or behavior state. If limiting log to track0, MUST mark track0-only/multi-track-limited and do not infer all-track state. No prospective hold scoring. Wrapper fail reads only prior completed observation with explicit age and seq; no same-failed-cycle claim. Negative/invalid age or owner mismatch => unavailable.

## 3. Bounded logs and decision gate

1Hz compact summaries: valid/invalid/mixed counts, gap extrema,best collision rank,delta ranges and identity status. Emit guidance transitions only when actual scored state changes. Preserve unthrottled native fail header; append previous-observation age/seq/context status. Retain enough chronological summary to relate mixed batches BEFORE failure, not only one aggregate after run. No per-batch dump.

Define **collision_wins = valid mixed batch AND min_coll<=min_free**. Positive gap<C is merely compensation smaller than full native increment; it is NOT winning and must not trigger trial. Repeated collision_wins near later failure with free alternatives supports principal considering ONE derived collision-cost trial. It does not authorize trial automatically or prove final-weight/failure causality. If gap always strongly positive, hypothesis lacks support. Invalid masks/idle prior context => no conclusion; no automatic heading hold.

## 4. Minimal verification and bounded handoff

Extend existing source-extracted diagnostic checker (or one outputs-only runnable C++ extraction) to test actual production diagnostic functions: normalized weight once;free/collision at pre0,1e3,1e5;midpoint ambiguous;power2/nonfinite/precision1e9 invalid;wrong owner/pointer/size or consumed reject;new same-time seq accepted;idle early return consumes and replaces previous context;positive gap<C does NOT win,zero/negative does. Allocation-exception paths reviewed for unconditional single parent call; do not add fault-injection framework. No production header solely for tests.

Build changed package once; run focused checker/relevant critic target. Diff review confirms zero new writes to data.costs,fail_flag,commands or original scoring order. No new YAML/version/CMake changes. Root then runs ONE same opposing scenario and writes chronological summary of baseline native fail, mixed-rank evidence and prior guidance age/state. Stop for principal decision; no Stage B, weight sweep or extra generic diagnostic architecture.
