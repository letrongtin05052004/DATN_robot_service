# Stopped far-cruise: first native failure geometry

First failure is **native master-map footprint collision already at current T0**, on robot's lower/body-side edge. It is not the earlier upper-wall-corner pattern. This does not establish physical contact or identify which map layer wrote the cells.

Read-only offline analysis of `live/launch_far_cruise.log`; no product edits, simulation/sensor/goal actions or repeated tests. Existing `check_costdiag.py` imported to validate same-run records: PASS. Reused integer boundary-walk function from `replay_costdiag_boundary.py`, checked against installed nav2_util LineIterator endpoint/advance logic, on first unthrottled raster set. JSON: `implementation/stopped_far_boundary_replay.json`.

## First failure facts

- Header seq1, sim144.892, wall1793644363.612462111; B1800/S48/dt.050, measured vx.56/wz−.05. T0 pose odom(4.483,.232,yaw.001), pose stamp144.880: age12ms.
- T0 center raw253, actual native footprint checker254. Thus current oriented footprint already intersects native lethal master cells; center253 alone is not that verdict.
- Subset225/225collide, all footprint-mediated other-center category; center254=0, unknown255=0, OOM=0, no-hit=0. TIME_HIST225hits at k0: first integrated future point dt=.050, not T0. Parent all-collision flag covers native sampled batch; subset distribution alone is not full per-batch provenance.
- Three representatives b0/896/1792 all logged pose(4.511,.232,yaw−.001), center253/fp254, k0=.050s. They share same raster and lethal boundary cells.
-15headers/warnings occur sim144.892–145.396, every later detail intentionally throttled; robot advances x4.483→4.702 while slowing vx.56→.28. Only first event has detailed geometry; do not assign its exact cells to every later fail.

## Boundary replay

Map origin(1.450,−2.800), resolution.050, size120×120; unclipped14×13rasters. Footprint ±.27longitudinal/±.26lateral. Replay of all four T0/REP polygons gives42boundary cells and score254.

| Record | Lethal boundary indices | Odom lethal cell centers | Polygon lower edge | Rounding check |
|---|---|---|---|---|
|T0|mx58…65,my55|x4.375…4.725,y−.025|y−.029…−.028|256/256 variants collide on my55|
|REP_0|same8cells|same|y−.029…−.028|256/256 same row|
|REP_1|same8cells|same|same|256/256 same row|
|REP_2|same8cells|same|same|256/256 same row|

Row55 spans odom y[−.050,.000). Native checker walks bottom footprint boundary through it. In an offline diagnostic counterfactual replacing only observed hit-row254 cells with253, replay score becomes253 for each record. No map/controller mutation performed. This isolates the raster evidence, not a proposed margin/cost change. ±.00050001 perturbations of each logged vertex cover3decimal rounding; every256corner-sign variant still hits row55.

No lethal intersection appears on upper footprint edge y≈.492, and no y≈.650 upper-wall row is present in this local collision witness. Nearby pre-failure lane-blocked probe at(5.16,.65) is separate geometry and does not explain these first-hit footprint cells.

## Body versus wall attribution

Closest preceding controller line reports robot(4.46,.23), live body(4.56,−.38), at wall1793644363.571. The lethal row lies on body-facing/lower footprint edge, consistent spatially with a nearby body/map envelope rather than the previously diagnosed upper-wall boundary. Prior active track one second earlier was(4.35,−.53), so live track/body position changed near encounter; this is observed chronology, not proof tracker error.

Master raster has no layer provenance. Static-wall, sensor-body marking, prediction-layer or overlapping-layer source cannot be distinguished conclusively from raw254 alone; world/map/odom transforms and time-aligned layer/cloud records are required to establish source. The supplied physical-world person/robot separation can remain safe while this native master footprint test collides, but those approximate world poses are not synchronized enough here for a fresh exact physical-gap claim. No contact claim, guard-causality claim, false-positive claim or sensor change follows.

Decision-bearing result: native failure at seq1 is immediate body-side/master-envelope footprint overlap already at T0, not long-horizon sampling or upper-wall-corner overlap. Remaining question is why that lethal master row occupies this body-side boundary at this time; retain original safety checks pending separate evidence/decision.


## Addendum: published body disk can account for all hit cells

`speed_guard_states.json` records identical observed-body odom center(4.5507494976834355,−.3828778313821912) at sim144.8 and145.1, bracketing first failure144.892. Source `prediction_layer.cpp` reconstructs current observed bodies as lethal254 at cell centers satisfying distance<=body_radius, with body_radius=clamp(cell_width/2,.2,.4); current radius.4 contract applies to this body message. Forecast marks are separately capped<=252 and cannot directly create254.

All8native-hit cell centers are within this .4disk: distances in increasing-x order are .398703434,.379327666,.365806682,.358802981,.358698521,.365499219,.378833380,.398044947m. This reproduces exact source disk predicate, including outermost cells, rather than merely noting proximity. Detailed values and audit TF conversions saved in `stopped_far_body_disk_check.json`.

Therefore this current-body disk is geometrically sufficient to account for **every** first-failure lethal boundary cell. It is not exclusive-source proof: diagnostic body state brackets the event but actual layer callback/update timing and source provenance are not in master raster; overlapping static/physical markings may also exist. No guard causality inferred.

## Addendum: center discrepancy and frame limits

Audit `map_from_odom` gives exact recorded map coordinates for that observed body:

| Audit time | Body odom | Converted body map |
|---|---|---|
|144.8|(4.550749498,−.382877831)|(3.445938241,10.856528887)|
|145.1|same|(3.447904849,10.856543892)|

Proxy scenario is stopped at world(3.65,11.025). Direct numerical map-minus-world differences are about(−.203,−.168)m, **not an exact physical error vector**, because map/world registration is not provided as an exact independent transform. Audit trajectory itself demonstrates nonidentity: near failure its world robot y≈10.2645 but map robot y≈10.2413, a≈.023moffset.

A bounded robot-relative estimate can avoid pretending map/world identical. Interpolate physical robot pose at144.892 between trajectory samples144.856/144.906: world(3.505293262,10.264509123,yaw−3.140621727). Using T0 odom pose(4.483,.232,yaw.001), rotate observed displacement into that physical robot frame. Estimated observed body world center=(3.437561641,10.879388924), versus proxy(3.65,11.025): estimated longitudinal/lateral components(−.2124,−.1456)m in world axes. Observed center range from T0=.618599m; physical proxy range≈.774136m; range shortfall≈.155537m. Projection of estimated error directly toward robot≈.182755m. These differ because error also has longitudinal component.

Thus data supports an approximately .15m lateral/range discrepancy near failure, compatible in scale with the proposed .14m leg-center hypothesis. It does **not** establish an exact .14m radial bias or the pair→single-leg mechanism. T0/TF/body stamps and interpolated physical pose have finite temporal/rounding error; raw scan/clusters and actual body message stamps are missing. Fresh bag can test whether cluster membership changes and center shifts at the same time; current evidence cannot confirm that mechanism or justify geometry/filter changes.
