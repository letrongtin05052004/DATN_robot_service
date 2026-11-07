# STATIC box: raw cluster and tracker discontinuity

Only raw sensing/tracker diagnosis. Product guard, MPPI config and simulator untouched.

## Result

First published false body: **sim 293.700000 s**, track born **292.100000 s**, body odom **(5.951805102, -0.422410237)**, map **(2.053461064, 10.893331500)**, velocity odom **(0.102858678, 0.109885986) m/s**, speed **0.150515241 m/s**. Published body absent at 293.6; present for 11 headers, 293.7–294.7; absent again at 294.8.

Root observation failure is **two false leg fits on a static box**, followed by a change in which visible box face supplies second fitted leg. No body-arc/proxy branch switch occurs in the track that latches. Pair center shifts 9.5356 cm in odom between 293.1 and 293.4, after two frames without a cluster; same track association survives. OLS/EMA interprets changing fit location as motion and crosses existing speed gate four pair observations later. `was_moving` then creates the discrete absent/present body output change.

## Replay fidelity and scope

Bag `live/static_fix_A_bag`: 1,965 `/dynamic_obstacle_tracks`, 1,965 `/dynamic_obstacle_bodies`, 1,962 `/scan`, 15,698 `/tf`, one `/tf_static`, one `/map`. Replayed only scan headers present in dynamic-track payload stamps, using original clustering, static-map exclusion, tracker, and latch condition. Instrumentation records list append/extend events and leg-fit inliers; geometry, candidate order and tracker equations unchanged.

**1,955 / 1,955 replayable headers match body cardinality and one-to-one positions within 1e-6**, including empty frames. Complete published track payload (positions, vx/vy, confirmation age) also matches 1,955 / 1,955. There are 11 nonempty body frames and one latch. This is not a nearest-neighbor-only fidelity claim.

Unavailable: processed headers 251.3/251.4/251.5 lack captured scans; 251.6–252.2 lack early captured TF. Replayed interval 252.3–447.7. Do not claim lossless replay of all 1,965 processed headers. Latch lies over 40 s after missing initial data. Bag `/map` used, no fallback snapshot. One map data checksum: `822be459fe0a6feaae2e583b1ff68f7c29003fcd15f5baea688c53e9dd8967c1`. Guard SHA256: `8a756ffaabcdabf9139bb227688ca08c27cc729a79dbb89891a9814a720c15e3`.

Known box world center (2,11.025), size (.4,.32), used only for retrospective association. Table coordinates are transformed **map** coordinates; no simulator identity entered detection. Approximate box extent x=[1.8,2.2], y=[10.865,11.185] gives context; map/world registration and LiDAR noise explain small offset and prohibit treating these bounds as exact per-return truth.

## Exact causal sequence

At 293.1, robust `leg_surfaces` returns two .067 m leg-prior fits, both near x=2.15, separated mostly along y. First fit is near lower/right corner; second fit uses right-face returns with x=[2.198296,2.212835], y=[10.987435,11.091461]. Their mean is (2.148057,10.966565).

At 293.2/293.3 no accepted candidate, but `.4 s` association retention preserves history. At 293.4, first leg remains near (2.144081,10.905158), but second fit relocates to (2.013056,10.896508), supported by lower-face returns x=[1.980207,2.052353], y=[10.824686,10.848132]. Pair mean becomes (2.078568,10.900833). This **right-face to lower-face fit substitution**, not real box translation, moves representative center diagonally. Pair association distance is below existing `.40 m` gate, so born time and old history persist.

At 293.7 second leg is (1.968978,10.895515), still supported by lower-face returns, x=[1.910254,2.045059], y=[10.826658,10.859197]. First leg is (2.137944,10.891148). Pair separation .169 m passes `.12 < separation < .32`. Both extracted via robust leg-surface fallback; no true leg, accepted body arc or proxy radius needed.

At latch, 1-second OLS window contains 9 observations, 292.7–293.7; raw OLS slope odom=(.122145577,.117846671). Previous EMA velocity=(.083571779,.101925302); `.5 previous + .5 OLS` gives (.102858678,.109885986), speed .150515241. Previous speed=.131806712 at 293.6. Track age=1.6 s satisfies age>.45; `.15 < speed < 1.2` sets `was_moving=True`. This is an explicit threshold-driven publication discontinuity from a continuous false-fit drift, not a claim that physical motion starts at 293.7.

| sim s | cluster supplying current point | map center x,y | estimated speed m/s | was_moving | published bodies |
|---|---|---|---|---|---|
| 292.100000 | pair | (2.150897, 10.961046) | 0.000000 | False | 0 |
| 292.200000 | pair | (2.153846, 11.037134) | 0.000000 | False | 0 |
| 292.300000 | pair | (2.157108, 11.000132) | 0.000000 | False | 0 |
| 292.400000 | no cluster (retained) | (2.157108, 11.000132) | 0.000000 | False | 0 |
| 292.500000 | pair | (2.145760, 10.978232) | 0.010170 | False | 0 |
| 292.600000 | pair | (2.154506, 11.016695) | 0.015750 | False | 0 |
| 292.700000 | pair | (2.157677, 10.993697) | 0.014109 | False | 0 |
| 292.800000 | pair | (2.161564, 10.983195) | 0.005371 | False | 0 |
| 292.900000 | pair | (2.151920, 10.980135) | 0.003753 | False | 0 |
| 293.000000 | pair | (2.154567, 10.983228) | 0.009057 | False | 0 |
| 293.100000 | pair | (2.148057, 10.966565) | 0.015508 | False | 0 |
| 293.200000 | no cluster (retained) | (2.148057, 10.966565) | 0.015508 | False | 0 |
| 293.300000 | no cluster (retained) | (2.148049, 10.966142) | 0.015508 | False | 0 |
| 293.400000 | pair | (2.078568, 10.900833) | 0.062483 | False | 0 |
| 293.500000 | pair | (2.065110, 10.897285) | 0.098340 | False | 0 |
| 293.600000 | pair | (2.063252, 10.894254) | 0.131807 | False | 0 |
| 293.700000 | pair | (2.053461, 10.893332) | 0.150515 | True | 1 |
| 293.800000 | no cluster (retained) | (2.053461, 10.893332) | 0.150515 | True | 1 |
| 293.900000 | no cluster (retained) | (2.053662, 10.894973) | 0.075258 | True | 1 |
| 294.000000 | no cluster (retained) | (2.053662, 10.894973) | 0.037629 | True | 1 |
| 294.100000 | no cluster (retained) | (2.053789, 10.896347) | 0.018814 | True | 1 |
| 294.200000 | no cluster (retained) | (2.053789, 10.896347) | 0.009407 | True | 1 |
| 294.300000 | no cluster (retained) | (2.052674, 10.896279) | 0.004704 | True | 1 |
| 294.400000 | no cluster (retained) | (2.052674, 10.896279) | 0.002352 | True | 1 |
| 294.500000 | no cluster (retained) | (2.052630, 10.896327) | 0.002352 | True | 1 |
| 294.600000 | no cluster (retained) | (2.052630, 10.896327) | 0.002352 | True | 1 |
| 294.700000 | no cluster (retained) | (2.051730, 10.896015) | 0.002352 | True | 1 |

After latch, no cluster renews `last_center` beyond 293.7. Raw ring support permits surface-only retention at 293.9–294.4 and halves vx/vy repeatedly (speed .075258 then .037629, etc.); body stays published because latch persists below motion threshold. Final short occlusion grace keeps it through 294.7; it expires at 294.8. `matched_this_scan` can be true for a synthetic retained history point, so table requires actual cluster match before labeling a row `pair`.

## Other branches: observed, not latch cause

Within .8 m of known box and after structural exclusion: 43 pair observations; 6 single-leg observations; 2 body-arc observations; 1 proxy fallback. Body arcs occur at 285.6 and 296.0; singles at 295.8,296.1,296.2,338.2,338.4,338.5; proxy fallback at 338.7. These branches do not produce another published body/latch in replayable bag interval. First raw accepted near-box hypothesis is body arc at 285.6; first published false body remains 293.7.

## Evidence and bounded implication

`static_box_raw_report.json`: coverage, fidelity, latch/full history and missing headers. `static_box_raw_frames.json.gz`: every replayed frame, near-box raw cluster branch and inlier supports. `static_box_raw_evidence.json`: compact causal window and exact branch occurrences. `static_box_raw_replay.py`: runnable original-algorithm replay; `static_box_raw_analyze.py`: assertion-based fidelity check and report generator.

Run from ROS2 workspace:

```bash
source /opt/ros/jazzy/setup.bash
python3 outputs/dynamic_avoidance_20261102/implementation/static_box_raw_replay.py
python3 outputs/dynamic_avoidance_20261102/implementation/static_box_raw_analyze.py
```

Both checks pass for recorded evidence. Principal decision should address unstable representative geometry and discrete body-coverage onset. Future all-unconfirmed-cluster body envelope remains a hypothesis needing separate design and collision-risk checks. No corner filter, motion threshold tuning or behavior change proposed here; current evidence does not establish a safe box/person classifier.

## OFFLINE early-publication comparison (no product edit)

Corrected padded-footprint distance exclusion: `.4 + math.hypot(.27,.26)` = 0.774833296 m. Select latched tracks first, then unlatched only when `last_center==t`, `len(points)>=3`, and center distance exceeds that exclusion; cap 40. No CV/forecast/tracker operation changed.

First eligible observation near box: {"sim_s": 291.7, "born": 291.5, "world": [2.15137947588228, 11.016726408586198], "robot_distance": 1.364302533151564, "history_count": 3, "speed": 0.0, "branch": "pair"}. First eligible observation belonging to subsequently latched track born 292.1: {"sim_s": 292.3, "born": 292.1, "world": [2.1571077958201696, 11.000131784428982], "robot_distance": 1.0490524744683458, "history_count": 3, "speed": 0.0, "branch": "pair"}.

Extra early cells across full replay: 7 cell samples over 7 / 1955 frames; maximum 1 added cells in any frame. Per-frame added-cell histogram: {"0": 1948, "1": 7}. These are ghost/publication-load metrics, not proof of human identity. Complete per-frame counts and distances: `static_box_raw_early_comparison.json`.

All old body sets preserved in every replay frame; original CV payload unchanged by construction. Assertions verify finite cells, exact-current center timestamps, at least three history points, exclusion radius, and a synthetic 45-clutter-plus-latched-human cap case. This checks publication timing/coverage only; no claim of safety, planner benefit, visible-return coverage, layer raster identity, or successful live navigation.
Candidate is **not refuted by late eligibility**: latching track would have body coverage before 293.7. This supports only timing feasibility; static clutter remains added LETHAL geometry.

Critical continuity limit: latching track is eligible only at 292.3, 292.5, 292.6, 292.7 and 292.8. At 292.8 robot distance=.803639 m; by 293.1 distance=.689298 m, inside exclusion, so early body is omitted before original latch. At 293.7 latch distance=.535862 m. Body layer TTL may briefly bridge omissions, but this selector check does not model it. Early eligibility therefore does not prove continuous box coverage or removal of near-robot onset. Seventh extra sample is body-arc track at296.0 (distance=.783423 m).
