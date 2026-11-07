# Ruling

**Candidate: OFFLINE FAIL under the pre-registered gates. Recorded as FAIL. No product trial now.**

Strict old-hypothesis identity (Δv≤.05 against old output, track count equal) does not measure safety for a change that deliberately alters inputs. The old output is not ground truth. At 407.4, old error vs the rough truth (-.3,0) is about .228 and new error is about .114, so the Δv=.248 is the new estimate moving toward truth. The gate was still pre-registered, though. Swapping it after a FAIL is a hidden relabel. Correct path: register replacement gates (v2) now, before any rerun, then judge against those.

What the data does support:
- Stopped segment improves clearly. Center error .0366 to .0151, false speed .0487 to .0232, n=71.
- Moving center error improves, .063 to .043.
- Moving speed improvement (.1153 to .1127) is noise. n=15 is too small, and the .30 max is a startup zero in both.
- Primary born is unchanged (104/104). No new primary ID.
- Worst center error .1647 is unchanged and comes from the arc/proxy raw fallback. Candidate does not touch it.

The 7 count-diff frames are fully explained by two events (410.0–410.4 = 5, 417.3–417.4 = 2). Explained is not proven safe, so those events need raw-leg checks (below).

# v2 gates (truth-referenced, register before rerun)

Per frame, OLD vs NEW, same replay:

1. **Raw support coverage.** Every raw leg return attributed to a person must lie within .4 of some published center. NEW must not uncover any return OLD covered. Hard gate at 410.0–410.4: if dropping the secondary hypothesis leaves any leg/arc return uncovered, reject.
2. **Retention truth.** At 417.3–417.4, the truth person must be within .4 of the retained NEW center and physically present. Otherwise it is a phantom: reject.
3. **Moving velocity vs truth.** For each of the 15 frames, `|v_new − v_truth| ≤ |v_old − v_truth| + .05`. Report confirmed-only (age≥.45) separately from startup zeros.
4. **Crossing veto.** Wherever old and truth lateral speed both exceed .18, new must also exceed .18. No sign flip on slow movers.
5. **IDs.** No new primary birth, drop, or switch. Confirmation age unchanged for matched IDs.
6. **Second recording.** n=15 moving frames is underpowered. Require one more bag or sim run containing a moving person plus a crossing person, with the same gates. Same-bag rerun carries leakage, so state that in the report.

Any gate fails: candidate rejected. Product stays unchanged. Next path is no compensation, plus native T0 raster diagnosis of arc/proxy fallback errors. No new tuning.

# Conditional product sim trial (only after v2 PASS)

All of these are required:
- GPT scoped source review PASS.
- 17 existing checks GREEN. The nearby-two-humans and crossing counterexamples are already among them.
- Full sim suite: static, opposing, stopped, crossing, removal, with repeats. Strict speed gate, gap≥.25, zero contacts.
- No radii change, no lost sensor, OLS 1s / EMA .5 formula unchanged.
- Stated limit: arc/proxy raw fallback errors can still cause native T0 failure. Candidate does not fix 144.8. Root cause of that event stays unproven because the raw scan was never captured.

Wiring in `process_scan` (3 lines, not applied):

```python
meta={}
candidates=clusters(points,(laser.translation.x,laser.translation.y),meta)
tracks=tracker.update(t,candidates,retention_points,(laser.translation.x,laser.translation.y),meta)
```

`near_structure` filtering keeps tuple identity, so meta keys stay valid. Filtered centers simply never look up their meta. Conflicting key resolves to `None`, which falls back to raw.

Skipped: new tuning and the gate framework. Add these only if v2 passes and the sim trial shows a residual failure.
Lead interpretation, registered before v2 evaluator runs: raw-return attribution uses simulation truth body collision cylinder radius .25 from proxy.sdf and captured non-structural raw returns. No truth enters product perception. Gate1 evaluated during confirmed body publication intervals; preconfirmation retains existing raw LiDAR/costmap observation and unchanged confirmation age, with both candidates' no-body intervals reported. Literal immediate-body publication would change existing .45s confirmation policy outside this experiment. During confirmed OLD body intervals, require all attributed returns covered NEW and none previously OLD-covered uncovered. Hard410.0–410.4 secondary case explicitly checked. Retention417.3/417.4 requires true presence and truth center within.4. Moving compares full odom vector from bounded world-proxy interpolation and exact odom-base transform, with confirmed subset reported. Same candidate fixed; no gates relaxed after evaluation. Same-bag learning leakage and prior v1 FAIL preserved. Second moving+crossing bag required before promotion. No universal body-safety guarantee from local returns.

Before second-bag evaluation: motion_opposing must have moving_frames>0; motion_crossing must have moving_frames>0 and crossing_veto_frames>0. Independent sign gate checks each odom velocity component when old*truth>0, rejects new*truth<0, including slow movers without arbitrary speed threshold. Zero new is not opposite sign; crossing magnitude gate remains unchanged. These are missing principal requirements, not acceptance relaxations.
