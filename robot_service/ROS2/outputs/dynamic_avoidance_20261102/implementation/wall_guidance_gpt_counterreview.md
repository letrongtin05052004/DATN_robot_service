# Wall-guidance counterreview — bounded candidate, not weight trial

**Trace supports a ratcheted clearance state and predicted wall-corner collisions. It does not prove allowing .80 restoration or swapping parallel lane probes alone fixes them.** Claude remains principal decision owner. No product/sim edits, goals or agents.

## What source and trace establish

Current probe is **9 points** (3 longitudinal×3 lateral), not5, at approximately robot-forward1m±.30, lane offsets±.28. It is a fixed grid-point stencil, not native oriented rectangle. Both live body and anchored body probes veto. Native actual padded footprint is .54×.52; full body marking radius.4 remains.

Baseline: initial commit.80; epoch1793639421.303 lane.80 rejected by upper probe(1.49,.66), cost254. Terms then lane.75. Epoch9426.209 lane.75 rejected at lower probe(2.81,−.06),cost254, shortly before native all-colliding batch51.035. reuseCommit ignores preferred argument and searches committed distance downward only; a .75 commit can never return to originally requested.80. On all-blocked, matched commit persists but current preference invalid, so lane/heading/cruise can disappear while physical predictive gap remains. Last Adam absent during native all-collision, so terms do not show exact failing-cycle guidance validity.

Offline native boundary replay proves3 representative future footprints touch upper wall row. T0 footprint253 is noncolliding. These support a future corner-sweep problem, not current collision. Old point probe can be both too conservative for a parallel rectangle and incomplete for turned corners; current evidence does not establish which predicate replacement will improve both.

## Geometry of restoration

With anchored body y~−.52, selected.75 gives robot lane y~.23. Live observed body y−.437 gives lateral separation~.667, barely above .26 robot halfwidth+.4 body envelope=.66 (parallel only,~.007 clearance to marked disk). Original.80 lane y~.28 gives~.717 separation,~.057 margin to disk. Critic's predictive physical radius.30 is distinct from body-marking.4; never substitute one for the other. With wall face row beginning.65, parallel lane y.28+halfwidth.26=.54 clears it, but turning .5rad raises corner lateral extent~.358 and front/trajectory drift can enter .65. Thus restoration helps body-side margin while reducing wall margin. Same-side bounded restoration is defensible as candidate, not monotonic safety improvement.

## Minimal justified candidate / gate

Do not keep invalid heading/cruise active unconditionally: invalidity may correctly represent wall/body obstruction. Do not change collision_cost without competitive native mask evidence. No generic planner/new route machinery needed for first candidate.

A coherent small experiment can replace point-stencil **guidance feasibility** with native oriented-footprint predicate and permit same-side restoration **only up to original nominal.80**, with persistence/hysteresis. This is a safety-predicate alignment plus bounded state-recovery hypothesis; retain parent CostCritic, predictive gap, raw/body marking, CM, margins and all speed criteria. New predicate must classify unknown/OOM with native policy and use actual getRobotFootprint; cost253 alone must not imply collision when native footprint mode says otherwise. It must not drop explicit physical body/wall margin because inflated-center checks differ.

Mandatory narrow gate before implementation decision: on recorded geometry/current heading, compare .75/.80 target corridors in live AND anchored frames using actual footprint at longitudinal samples already relevant to prediction (not only target center at parallel axis). Include current orientation and candidate trajectory orientation/corner sweep. A parallel nominal lane check alone cannot certify transition. Native boundary raster evidence is sufficient to reject any sampled candidate crossing wall; no need to diagnose indefinitely or invent a broader planner. If same-side .80 transition fails wall predicate, restoration not permitted; invalid guidance remains free to stop.

Original nominal must be preserved separately from reduced current distance, not re-derived from mutable live jitter. Restore only after repeated clearance evidence on same side and bound, retaining normal .70 lower limit and no opposite-side flip. Hysteresis details need one clear specification, not extra tunable YAML for experiment. Threshold must not replace true feasibility checks. This changes guidance selection, so zero-scoring-change claim would be false even though physical safety critics remain untouched.

Small validation set should separate hypotheses: pure geometry checks (parallel clean, turning corner wall254, live-body blockage, unknown/OOM, allblocked), state check (.80→.75→clear restores.80; never>.80 or sideflip), then ONE same opposing runtime with current diagnostics. Require no native-failure burst, strict crawl/straight gates, physical gap/contact no regression, goal/Home/proactive/audit PASS. If predicate accepts clean lane but optimizer still collides, failure falsifies lane-selection-only explanation; do not add weights. Stopped/crossing follow only if opposing passes, before broad fix claim.

**Decision boundary:** allowing bounded restoration with oriented transition validation is a defensible minimal experiment. Blind restoration, parallel-only footprint swap, or retaining heading across invalid commit is insufficiently justified. Existing trace proves ratchet happens; it does not yet prove restoration trajectory feasible or establish it as production fix.
