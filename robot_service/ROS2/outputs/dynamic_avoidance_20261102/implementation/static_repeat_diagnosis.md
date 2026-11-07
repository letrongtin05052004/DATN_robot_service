# Static repeat: measured failure diagnosis

**Root mechanism identified: static box facets become false paired-leg/body track; view-dependent fitted center drift crosses movement threshold, creating synthetic lethal person envelope around box. Inflation then makes robot start inscribed/occupied, causing MPPI failure and terminal Smac StartOccupied on Home. Preserve person radii and safety layers; repair classifier evidence.**

Outbound succeeded; Home aborted status 6/error 205. Actual box clearance minima remain positive: .12136 m outbound and .12010 m return. Final world robot pose is (1.76548,11.57026), yaw .270229; planner rejects rounded map start (1.73,11.55). Their approximately .041 m difference does not support large localization drift as primary cause. Prior static22b pass does not invalidate present reproducible perception failure.

Read-only evidence: `live/static_repeat.json`, control/trajectory, `static_debug_bag`, `static_scan_capture.json`, launch log; current `dynamic_speed_guard.py` and `prediction_layer.cpp`. Extraction artifact `implementation/static_repeat_extracted.json`; runnable extraction `implementation/extract_static_repeat.py` reads recorded bag using rosbag2_py + deserialize and exact-stamp TF, with no robot/control calls. No product edits/tests/runtime actions.

## Measured chain

| Sim time | Measurement |
|---|---|
| 1075.5 | Box scan segment 67 raw points, bounded to 40 by classifier. `rectangular_corner=False`. `leg_surfaces` produces two false legs (6.137972,-.620780), (6.142519,-.484219), paired center (6.140246,-.552500) odom. |
| 1075.6 | Same box segment 71 points yields center (6.082856,-.630191). View change shifts inferred body despite box being static. |
| 1075.8 | Center (6.035649,-.628918); replay OLS/EMA velocity (-.0494,-.0716). |
| 1076.0 | Center (6.056038,-.626298), velocity (-.091366,-.111641); guard reports `imminent_close_body`, limit .001. |
| 1076.1 | Raw segment 81 points yields false legs (6.130286,-.628234), (6.008444,-.622335); midpoint (6.069365,-.625285) exactly matches recorded confirmed track and guard `observed_bodies`. Velocity (-.099132,-.115680), speed .15234 m/s, crosses .15 movement confirmation. Track age 8.0 s. |
| 1076.1–1077.1 | `observed_bodies` persists although velocity decays below threshold; intended stopped-person retention now retains false box body. |
| 1077.2 | Guard observed bodies becomes empty. Extra occupancy expires/clears shortly afterwards. |

Replay uses raw captured scan points and actual `clusters`/`Tracker` functions, restricted candidates to box neighborhood. Through onset 1076.1, replay centers/velocities match recorded tracks to shown precision. Later replay without setting runtime `was_moving` does not reproduce retained track; retention evidence comes directly from recorded guard/tracks and source. Structural-map filter was not replayed; exact matching published candidate/track and box location show filter did not remove this cluster at onset. No Gazebo identity is used by detector or proposed repair.

Exact-stamp map transform puts first confirmed body at (1.89323,11.09918) at1076.1, inside physical box rectangle x=[1.8,2.2], y=[10.865,11.185]. Later fitted body shifts to (2.07443,11.10233) at1076.8, also inside box. Static raw scan at1076.1 maps to real top/left box facets: representative top returns y~11.15–11.175; these returns do not form outer round body surface at y11.4–11.475.

## Costmap proof

At fixed planner start (1.73,11.55), published global occupancy changes:

- 1075.931: 74; 33 nearby lethal cells in box ROI.
- 1076.939: **99 (inscribed obstacle)**; **196** nearby lethal cells, round envelope extends to y11.475 and x2.425.
- 1078.048: 74; 37 nearby lethal cells, returns to box contour.

Local costmap changes similarly: start-cell occupancy 64 before1076.164, **99 from1076.164 through1077.037**, 74 at1077.347 after body stream clears. Global marker at (2.075,11.475) lies .290 m above true box top, without matching raw scan surface. Circle geometry matches source current-body radius .40: guard publishes `.80` diameter; PredictionLayer writes lethal cells inside circle, then inflation grows inscribed region. Grid occupancy 99 is translated inscribed cost, not raw lethal100; it is sufficient for planner start collision. This distinguishes physical scan marks from reconstructed body occupancy.

Direct `/dynamic_obstacle_bodies` was not recorded. Attribution is nevertheless strongly constrained by exact guard `observed_bodies` values (generated from same body_cloud before publish), tracks, source `.80` diameter, transient disk shape and synchronized onset/expiry. Forecast mark_cost120 is soft; **current-body reconstruction is a separate lethal path** in PredictionLayer. Prior review limited to critic/YAML did not inspect this path. Raw costmap layers before merging are absent, so individual cells cannot be labelled by publisher from bag alone; disk signature and source/guard data explain observed added region.

Launch ends with repeated optimizer failures followed by `GridBased plugin failed to plan from (1.73, 11.55) ... "Start occupied"`. Global occupied region overlaps robot start even while real box footprint clearance remains >.12 m. Exact optimizer internal all-candidate failure flag is not recorded, but local inscribed region explains native footprint collision rejection; terminal planner failure is directly measured.

## Narrow repair justified

Fix **false curved/paired-leg acceptance on noisy rectangular facets** in `dynamic_speed_guard.py`; retain .40 current-person envelope, .30 predictive person radius, CM, native collision costs, raw obstacle layer and movement thresholds. Lowering radii/costs or disabling body reconstruction would hide classifier error and weaken real-person coverage.

Concrete acceptance hole: `leg_surfaces` accepts two local cylinder hypotheses whenever their separation is .12–.32, without proving each is curved leg surface or that pair explains cluster rather than noisy planar facets. Existing global bend can come from box corner, then local almost-flat face fragments fit small circles. At1076.1 two false leg supports cover only26/40 points; at1075.6 only23/40. A coverage threshold alone is insufficient (some false pairs already cover >60%); simply increasing one tolerance is not evidence-backed.

Minimum candidate repair: evaluate competing planar/rectangular facet evidence before promoting local pair, or require each leg hypothesis to have independently measurable convex arc support beyond noise. Preserve genuine single-leg/paired-leg and faceted-cylinder cases via replay fixtures. Choose exact geometric test from recorded static and real-person scan segments, not guessed thresholds. Leave tracker OLS/EMA and stopped-person retention intact unless replay proves separate defect; fake velocity here is downstream of changing false centers.

Required focused evidence before next acceptance: regression from recorded box frames around1075.5–1076.1 must yield no confirmed dynamic body; real stopped/walking paired-leg and faceted-cylinder fixtures must still confirm/retain; static outbound+Home must complete with raw physical box still marked and positive clearance; opposing/stopped/crossing dynamic cases must retain safety stop and proactive passing. Include `/dynamic_obstacle_bodies` and predictions in next capture to remove remaining provenance gap. Current `avoidance_verified=true` describes outbound geometry, not whole-task/Home acceptance.

Reduced fixture: `static_repeat_fixture.json` contains 12 contiguous isolated box-group frames1075.0–1076.1 (812 raw points, ~77KB), including1075.7 no-detection gap, sensor origin, current false fits, rectangular-corner result and individual leg support indices after production40-point bound. Failure frame alone reproduces exact false midpoint. `extract_static_repeat_fixture.py` regenerates it from saved capture. Recorded velocity is reference from full history; isolated short fixture does not assert exact historical EMA initialization. Expected repaired behavior is rejection, not reproducing documented false outputs.
