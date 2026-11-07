# Temporal raw-surface motion ruling

**Reject zero-vs-CV nearest-neighbor support score as a motion-suppression gate. Diagnostic signal is promising on box, but observed visibility/identity ambiguity creates real-mover counterexamples. Preserve existing CV and classify inconclusive evidence UNKNOWN, never static. No product edits.** Real moving-human sequence is being captured by parent; not yet evaluated here, so no deployment claim.

Runnable experiment: `python3 outputs/dynamic_avoidance_20261102/implementation/experiment_surface_motion.py`; evidence `surface_motion_experiment.json`. No threshold sweep. Score is symmetric mean nearest-neighbor squared distance between old and current raw cloud, comparing zero translation against known synthetic translation or observed fitted-center displacement over one second. Report square root for metres. This deliberately tests whether raw-surface matching can validate apparent fitted-center motion, not a replacement tracker or motion model.

## Static capture

Processed all1445 frames (sim1001.3–1145.7). Offline fixed ROI isolates known box neighborhood odom x5.5–6.6,y-1.15–-.1; it is diagnostic ground truth, not a deployable filter. Run current cluster fitting, compare oldest/current center one second apart, retain windows with apparent displacement >=.12 m (diagnostic selection, not changing production .15 threshold). Seven windows qualify. Zero translation fits better in6/7, demonstrating apparent fitted motion can disagree with mostly stationary raw surface.

| Current stamp | Zero RMS | Apparent CV translation RMS |
|---|---:|---:|
|1075.8|.01246|.08268|
|1075.9|.01239|.07437|
|1076.0|.01433|.07315|
|1076.1|.02748|.07655|
|1076.8|.09015|.06565|

At1076.8, actual static box favors nonzero translation because newly visible surface/changed support shifts registration. Thus simple winner rule does not even consistently identify static box. Center difference across1s is not exact production OLS+EMA velocity; final implementation would need evaluate same timestamps/window, not equate this experiment with production replay.

## Synthetic positive controls and counterexamples

-45 raycast two-cylinder scenes: speeds .15/.3/.6 m/s;3 translation directions;5 leg-separation headings; origin changes from(-.1,0) to(.15,.1) across1s. Current visible surface derives from nearest ray-cylinder hit, including self-occlusion. CV translation beats zero in all45. This validates basic score on controlled, noiseless rigid geometry, not real articulated walkers.
-81 center-normalized translations of recorded pedestrian leg shapes: all3x3 old/new shape pairs,3 speeds,3 directions. Normalize each captured shape by its baseline fitted center before known translation, retaining observed shape differences. Four cases at .15m/s prefer zero despite known moving synthetic center. For example oldfixture2/newfixture0, +x.15: zero RMS .04272, true CV RMS .06019. This is a deliberately constructed visibility/shape stress case; normalization uses fitted center, so it is not ground-truth real-human motion evidence. It disproves unconditional score assumption for varying observed supports.
-The unnormalized cross-fixture translation experiment has6 zero preferences but mixes original captured body-position changes with synthetic translation; retained as stress output only, not clean positive proof.
-Explicit identity/occlusion counterexample: two legs spacing .15 m move .15m across1s along separation; oldvisible legA becomes occluded while translated legB now occupies same old world surface. Raw clouds can match exactly: zero RMS0 versus CV .11488. At spacing .30 / speed .30 the same ambiguity exists over1s. At .60m/s analogous swap requires .5s; this last example is labelled .5s, not1s. Other-leg occlusion is externally imposed construction; natural occurrence frequency is not measured. Point identity is unobservable from these clouds alone.

No moving target should be marked static just because zero registration wins. Equal/stationary raw returns can belong to newly visible other leg, background or box; missing corresponding moving support can mean occlusion. Optimizing translation via ICP/NN cannot recover information absent from measurements and can slide along planar facets.

## Minimum falsifiable observable / next plan

1. Keep CV predictor, OLS/EMA, confirmation/retention and body radii intact. Add evidence collection only: per-track old/current raw support, source scan indices/bearings/ranges, sensor origins and timestamps across same1s regression window, association and fit support history. Current centers alone are insufficient.
2. A surface-motion validator needs independently justified correspondence and visibility coverage: distinguish persistent same physical surface from alternating limbs/background; distinguish missing support from free-space contradiction. Score/margin without these checks cannot authorize suppressing a moving body. Treat all insufficient support, changing occlusion and ambiguous matches as UNKNOWN with existing conservative behavior retained.
3. Candidate must explain box1076.1 without suppressing known translated positives, recorded real walking/stop sequences, occlusion and leg-swap stress cases. Expose score and coverage rather than one confidence boolean; no thresholds approved here. A successful diagnostic ranking does not yet provide safe negative motion evidence.
4. Evaluate newly captured real opposing-human bag with exact-stamp transforms and scan support/provenance before further design. Record true scenario timing separately from control; no simulator truth enters tracker. Need real .15/.3/.6 or measured relevant speeds, changing origin and partial occlusion, plus stopped-person retention. If any real mover becomes static/loses body on this test, reject candidate.

This evidence supports architectural investigation of identity/visibility-aware surface support, but not deployment of a raw-NN veto. Static/dynamic reliable behavior remains pending.


## Real opposing-human bag validation

Read closed `live/person_temporal_bag` via rosbag2_py and exact scan-stamp TF into odom; script `extract_person_temporal.py`, measurements `person_temporal_experiment.json`. Bag contains1262 scans,1266 tracks and current-body clouds,452 guard states. Select frames with exactly one recorded moving track speed>=.12 and raw contiguous scan groups within .35 m of track; retain nearby raw points within .5 m. This selection is track-assisted diagnosis, not independent point identity or a proposed runtime association rule.

68 matched frames yield58 one-second comparisons, current measured track speed .24874–.39500 m/s. **All58 prefer fitted-displacement CV translation over zero.** First example2529.4: zero RMS .26281 m versus CV .11348 m. Current pose changes and actual scan occlusion are present; this is positive evidence on one opposing-human trace. Parent reports outbound/Home succeeded, no contacts, minimum gap .285937 m; speed audit failed crawl/heading/straight-window, so trace is diagnostic and not acceptance.

Small exact-TF raw fixture `person_temporal_fixture.json` stores12 frames across1.1 s, with .5203 m sensor-origin displacement and source origin/track/raw groups, comparable to static fixture. No synthetic generated geometry replaces captured points. Original groups and flattened selected points are both retained so future work can inspect possible background contamination.

**Ruling unchanged: useful observed separation, not safe suppression classifier.** Real trace supports score sensitivity at approximately .3m/s, but does not cover real .15/.6m/s, leg identity swaps, stopped-body retention, crossing or all occlusion patterns. Prior normalized shape stress cases and visibility-swap counterexamples remain; successful58 windows do not erase them. Static capture itself has a window where moving translation wins. No common deployment threshold or safe static claim follows. Architectural decision required: add identity/visibility/negative-free-space evidence or use score as diagnostics only. Preserve CV and body safety when evidence ambiguous.
