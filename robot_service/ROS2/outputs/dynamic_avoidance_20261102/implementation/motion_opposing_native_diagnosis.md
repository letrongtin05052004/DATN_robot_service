# Opposing motion repeat — first new native failure

**Seq518 / sim1912.274 is a near-future native master-map footprint collision on the lower, body-facing edge. Current T0 is not lethal.** All three logged representatives hit the same single cell at k1 / .100 s. This is a discrete native checker result, not physical contact or exclusive layer attribution.

Scope: only this new failure in `live/launch_far_cruise.log:4567`. Outputs-only raster replay; no production edits, test suites, simulation, goal actions, tuning, perception-fixture rebuild or prior-pass reopening. Evidence: `implementation/motion_opposing_native_replay.json`; reproducer: `implementation/replay_motion_opposing_native.py`.

## Logged event

- Header: B1800, S48, dt.050, point_step1, fail_flag1; measured speed(.35,0,−.19), odom pose(2.666,.218,yaw.122).
- T0 pose stamp1912.260, age.014 s, center220, actual native fp253. Replay also yields253, with no boundary254.
- Subset225/225 hit `fp_other`; center-lethal0, unknown0, OOM0, no-hit0. All225 sampled first hits lie at k1, not T0 or k0. Header/native fail_flag reports the full-batch all-collision condition; subset cells alone do not enumerate all1800 trajectories.
- Representative b0 / b896 / b1792: pose(2.701,.223), yaw .101 / .105 / .105, center223, native fp254. All k1, t_fut.100 s. Optimizer failure follows at log4581.

## Exact boundary witness

Reused the previously reviewed `line()` implementation from `replay_costdiag_boundary.py` through AST extraction without running that script's IO. Its integer numerator/denominator stepping and inclusive endpoints were checked against installed `/opt/ros/jazzy/include/nav2_util/nav2_util/line_iterator.hpp`. Same installed1.3.13 CostCritic source retains native footprint collision evaluation and all-trajectories-collide failure. World-to-map truncation uses logged origin(−.350,−2.800), resolution.050; polygons and master rasters are those logged for this event, all unclipped.

| Record | Boundary cells | Replay score | Lethal boundary cell | Odom cell center | Edge |
|---|---:|---:|---|---|---|
| T0 | 43 | 253 | none | — | — |
| REP_0 / b0 | 42 | 254 | (61,54) | (2.725,−.075) | polygon vertex1→2, local negative-y side |
| REP_1 / b896 | 42 | 254 | (61,54) | (2.725,−.075) | same |
| REP_2 / b1792 | 42 | 254 | (61,54) | (2.725,−.075) | same |

Cell spans odom x[2.700,2.750), y[−.100,−.050). For REP_0, struck edge is (2.996,−.009)→(2.459,−.063); REP_1/2 edge is (2.997,−.008)→(2.460,−.064). This is the integer rasterized edge: do not interpret the cell center as an exact continuous polygon intersection. No other edge hits254 in these four witnesses.

Each of the256 independent ±.00050001 perturbations of the eight logged vertex coordinates preserves the same representative hit cell. T0 remains noncolliding in all256 variants. Thus three-decimal vertex logging uncertainty does not change this conclusion.

## Body side versus wall side

Closest preceding controller body log (sim1912.179) gives robot(2.63,.21), body(2.80,−.54), velocity(−.26,−.05), body age.079 s. The struck lower edge faces that body. It is opposite the upper-side wall pattern previously diagnosed near y≈+.65/.675. This event has no upper-edge254 intersection; earlier lane probes elsewhere are not this collision witness. This establishes side and location, not the source of the lethal master cell.

Existing `live/leg_v2_motion_capture/opposing/speed_guard_states.json` supplies a closer bracket, without rebuilding perception:

| State sim time | Published observed-body center, odom | Distance to struck cell center | Inside .4 m disk |
|---|---|---:|---|
| 1912.1 | (2.800144687,−.540206764) | .471236731 m | no |
| 1912.2 | (2.832970214,−.454322809) | .394389858 m | yes |
| 1912.3 | (2.816957710,−.453069025) | .389091773 m | yes |

Both immediately bracketing body centers have a .4 m current-body disk geometrically sufficient to mark the one hit cell. The recorded body center shifts toward positive y between1912.1 and1912.2; this chronology is relevant to the next principal decision. It does not prove a pair/single branch transition, tracker defect, callback timing or exclusive layer source. Actual map-layer receipt/update timing and layer provenance are absent from this raster. Static/sensor/body/overlapping markings remain possible sources. No causal conclusion follows from the older rounded body log alone.

## Acceptance boundary

Opposing case report is FAIL; goal accuracy succeeds, contact samples/steps are0, speed_pass=false. Reported minimum conservative physical clearance is .231591280 m. Although artifact `clearance_pass` is true, that value is below root's unchanged >=.25 m gate and cannot establish root clearance acceptance. No waiver or new threshold is proposed.

Decision-bearing distinction: this failure begins with fp253 at current T0 and converges to one body-side254 cell within .100 s in the three representative futures; the bracketing published current-body disks can account geometrically for that cell. Neither upper-wall impact nor immediate T0 overlap is supported by this witness. Principal can assess this bounded evidence alongside the ongoing evaluator; no tuning or deployment is authorized by this diagnosis.
