# Static classifier ruling

**No candidate yet satisfies both static rejection and preserved near-touching pedestrian evidence. Do not implement Claude corner patch as solved fix, or tune movement/radius thresholds.** Production untouched; experiments run source copies in memory and write outputs only.

## Architecture correction

Claude `claude_box_architect_next.md` correctly identifies small-circle fit versus planar-model ambiguity, but assumes false legs occupy orthogonal facets sharing vertex. Actual trigger1076.1 has centers (6.130286,-.628234), (6.008444,-.622335), separation **.121985 m**: both hypotheses arise on same near-horizontal box facet. Orthogonality conjunction never fires. Implementing supplied TLS corner patch literally leaves all **11/11** current false outputs unchanged across12 frames, including exact trigger. Three recorded pedestrian fixtures remain detected, but failure is unsolved. Proposed `.03` vertex gap has no measured justification and cannot fix a branch whose angle gate already fails.

Runnable: `python3 outputs/dynamic_avoidance_20261102/implementation/experiment_claude_pair.py`; evidence `claude_pair_experiment.json`.

## Candidate experiments

| Rule | Box result | Recorded legs | Additional evidence | Ruling |
|---|---|---|---|---|
| Claude conjunctive inlier TLS / orthogonal / vertex |11 false outputs remain|3/3 retained|Exact triggering midpoint unchanged|Reject as fix|
| Each leg circle MSE must beat TLS line MSE |At ratio1,7 false outputs remain|3/3 retained|Stricter ratios .75/.5/.25 drop recorded pedestrian frame|Reject simple model-score threshold|
| Endpoint or fitted whole-part robust corner |Partial box rejection|Aggressive setting drops recorded leg|Fitted .8 quantile also labels9 true synthetic circles as corners|Reject widening corner gate|
| Continuous long planar facet >leg diameter, pair-only veto |0/12 box outputs|3/3 retained|100 noisy true body arcs, existing synthetic single/pair, dense body retained; **1/25 raycast true leg views lost**|Promising evidence, not safe rule|
| Resolvable inter-disk bridge outside both .067+.018 envelopes, >=3 collinear points |Rejects only4/11 false pairs|Not proposed for deployment|Exact1076.1 has only1 bridge point, overlapping nominal disks|Insufficient as sole fix|

Scripts/evidence: `experiment_leg_models.py` / `leg_model_experiment.json`; `experiment_box_facets.py` / `box_facet_experiment.json`; `experiment_fitted_facets.py` / `fitted_facet_experiment.json`; `experiment_pair_long_facet.py` / `pair_long_facet_experiment.json`; `experiment_bridge.py` / `bridge_experiment.json`.

Long-facet candidate uses TLS on consecutive raw-order runs, no consecutive gap > existing .067 leg radius, projection span >2*.067, max line residual <existing .018 inlier band and mean <existing .009 accepted residual. Applied only when returning two legs, preserving single-leg branch. Despite using existing scales, changed model semantics need validation: raycast two .067 cylinders at spacing .12 m, separation heading .8 rad, range2 m, deterministic .003 radial noise produces valid baseline center (2.000175,.000485) but candidate rejects. This counterexample is stored with before/after output. Existing fixtures alone were insufficient to expose it. At spacing .14,.17,.22,.30 and other tested headings no new drops occurred; this is finite experimental coverage, not proof.

## Bridge result and identifiability limit

At1075.0/1075.1/1075.4/1075.8, pair gaps are .049–.066 m, >2*.018 noise and have3–5 bridge points fitting line within .0012–.0063 m. These are strong contradictory two-cylinder evidence.

At exact1076.1 falsepair spacing .121985 is **less than diameter .134**, nominal gap=-.012015. Only1 point lies between fitted centers outside both expanded .085 disks. At1075.2 similarly negative gap;1075.5/1075.6 have0 bridge points. Therefore requiring resolvable positive bridge gap preserves desired .12 near-touching edge but cannot reject exact failure pair. Removing that guard still fails1076.1 (one point). A bridge-only3-point rule cannot meet all-frame rejection criterion. No claim of generic geometry impossibility is made; this specific fitted-center/bridge observable is insufficient.

## Minimum repair plan

1. Keep failure fixture and explicit near-touching raycast counterexample as paired regression requirements. Desired static result is no promoted moving body across full sequence, while real single/paired leg evidence and stopped-person retention survive. Do not accept merely lowering fabricated velocity below .15 on this one trace.
2. Improve hypothesis evidence at `leg_surfaces` return, using full ordered facet context/negative planar evidence rather than fitted centers alone. Preserve raw40-point bound, all safety margins and OLS. Bridge evidence can confidently reject identifiable separated false pairs; ambiguous overlapping pairs must remain conservatively accepted unless additional raw-surface or temporal planar-model evidence distinguishes them.
3. For full fix, compare an actual continuous planar-facet model against pair model over raw support/context, including returns outside selected inliers and observed gap, or carry independently supported static-facet evidence across associated observations. Exact rule needs another experiment proving both trigger rejection and near-touching preservation; no numeric tolerance is approved by present evidence. Scope remains classifier, not person radii, speed thresholds or lethal-envelope deletion.
4. Implement only after concrete candidate passes:12-frame box group regression plus prior static_box_return fixture;3 recorded pedestrian fixtures; synthetic near-touching/occluded/rotation cases; existing true body/faceted proxy behavior. Then capture actual static outbound+Home and dynamic stopped/opposing/crossing cases. Previous static22b PASS is insufficient.

No production-ready patch claimed. Experiments establish what fails and give reproducible counterexamples; next implementer should not promote exploratory long-facet helper as accepted fix.

## Follow-up: revised apex notch and original-bound TLS

Claude revised apex-notch patch was executed literally from `claude_box_architect_revised.md` in `experiment_notch.py`; results `notch_experiment.json`. **Reject as fix:**3 false box outputs remain (1075.0,1075.1,1075.4); recorded pedestrian frame12860.8 is dropped; raycast real pairs are newly dropped at spacings .12/.14/.17 and oblique headings .8/.4/.4 rad. Synthetic pair/single/dense body and100 body-arc cases remain, demonstrating why those checks alone miss regressions. Claimed `.037` minimum notch for “any bearing” does not transfer to oblique partial occlusion and fitted-center uncertainty; do not use claim as geometric guarantee.

Root-requested whole-part TLS two-line model with **original** `.012` maximum straightness, `.3` orthogonality and original face-span guards was tested with zero/one/two trimmed endpoints. `experiment_tls_trim.py` / `tls_trim_experiment.json`: all three leave10 false box outputs (only1075.6 plus original no-detection1075.7 rejected). Three recorded legs retain output, but true synthetic circle gate false positives increase from1 without trim to13 with one trim and19 with two. Endpoint anchoring is not sole defect; trimming does not resolve interior facet scatter and can turn genuine small arcs into apparent right-angle line pairs.

Actual whole box group contains corner/extended facets; sampled endpoints at1076.1 span x5.809–6.200, y-.701–-.491. Selected false-leg supports lie predominantly on same flat face. Thus whole-part L geometry exists, yet original max-error bounds do not separate all noisy observations. No candidate above is approved for Gemini implementation as a finished fix. Safest next bounded task is model-selection experiment retaining explicit counterexamples, followed by independently reviewed passing candidate; avoid multiplying ad hoc geometry exceptions.


## Final scoped experiment: two-facet TLS RMS

Executed exactly requested estimator: whole-part split TLS; RMS <=.012; hi>=.14, lo>=.035; absolute direction dot<=.3; original >=7 total points and >=3 points per split side. No sweep. `experiment_rms_facet.py` / `rms_facet_experiment.json`.

**Counterexample found; reject as ready fix.** All12 box frames reject, but third recorded pedestrian fixture is lost (stamp listed in source fixture). Existing100 noisy true-body arcs, synthetic single/pair and dense body remain detected. Four new raycast leg drops: spacing .12 at heading .4 and .8 rad, spacing .14/.17 at heading .4 rad. At .12/.4 baseline sees partially occluded single output (1.942812,-.023272), but whole-part gate removes it before leg handling. Thus long facet>=.14 does not guarantee separation from two overlapping/occluded real leg observations: combined pair supports span beyond one leg diameter. RMS estimator alone broadens planar acceptance enough to reject those observations, even with unchanged numeric constants.

Architectural escalation warranted before another geometric exception. Preserve collected negative and positive fixtures as review constraints; no production patch approved by this experiment.
