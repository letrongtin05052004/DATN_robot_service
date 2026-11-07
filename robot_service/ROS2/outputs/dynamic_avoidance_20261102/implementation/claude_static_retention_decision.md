# Decision: CONDITIONAL APPROVE (offline first, then one static trial)

Proposal is not new hold. It reuses existing Tracker lifetime, so approve with gates below.

## Why it holds

- **First track:** last_center 291.7. Retained while `t-291.7<.4`, so it covers 291.8, 291.9, 292.0. The 291.8 message is nonempty, which serves global 291.856 (age .056 < .6).
- **Second track:** last_center 292.8. Retained 292.9–293.1, and 293.2 is excluded because `.4` is not `<.4`. Global 293.020 is served by header-latest 293.0 and by bag-order-latest 292.9, both nonempty.
- Both pre-latch headers become covered on paper. Must be proven by replay, not by this arithmetic.
- `.4+hypot(.27,.26)+.5*hypot(.05,.05)=.8101886` covers raster half-diagonal. Accept. No margin reductions.

## Rule (exact)

```python
# ponytail: early body = existing Tracker retention only (<.4s, no new hold); stale center not extrapolated.
# Upgrade: velocity-projected center once planner replay proves need.
age = t - tr.last_center_t
early = (not tr.latched and 0.0 <= age < 0.4 and len(tr.history) >= 3
         and math.isfinite(cx) and math.isfinite(cy)
         and math.hypot(cx - rx, cy - ry) > 0.8101886)  # rx,ry = robot pose at t, not at last_center
```

Latched first, cap 40, order unchanged.

## Offline gates (all must PASS before trial)

1. **Retention source proof.** Cite the Tracker lines showing that unmatched non-latched tracks are deleted at age `>=.4` exactly, with no synthetic history append. If the source uses `<=` or a different constant, use the source value and do not tune it.
2. **AST check** still shows exactly one loop substitution. Tracker, CV, latch, forecast, TTL and topic are unchanged.
3. **Robot pose** used for exclusion is evaluated at publication `t`.
4. **Replay join** recomputed with candidate messages. Both 291.856 and 293.020 must have nonempty early by header order and by bag order. 290.843 must stay empty.
5. **Counterexamples:** age `-.01`, `.3999`, `.4`, nonfinite, history 2, distance `.8101`/`.8102`, and clutter-before-latched ordering.
6. **Report:** extra-cell count per frame, max, and total. Flag if max >2/frame or if any early cell exists more than `.4s` after its last association.
7. **Existing test** passes.

If any gate fails, stop. Report the failure and do not adjust thresholds.

## Trial (exactly one, static, controlled)

**Preconditions:**
- Offline gates are green.
- The true baseline YAML is restored and its hash is recorded.
- The shim is not loaded.

**Capture:**
- Raw global costmap headers.
- Body topic.
- Robot pose.
- Min clearance.
- Speed.
- Nav result.

**Stop immediately and abort on any of these:**
- Contact, or measured clearance below the existing safety minimum.
- Nav native failure or 180s timeout.
- CV/old-body set differs from baseline.
- Nonfinite publish.
- Early cell inside `.8101886`.
- Phantom present longer than `.4s` after last association.
- Operator e-stop.

**PASS criteria:**
- The global header before 293.7-equivalent contains nonempty early body.
- Native failure is absent.
- All abort conditions are clear.

Static speed stays FAIL. A trial pass does not relabel acceptance.

## If rejected later (safer minimum, LiDAR only)

Fall back to the current candidate with no retention: `last_center==t` only. Accept the known coverage gap, and change nothing else.

Skipped: velocity extrapolation and planner/costmap replay. Add them when the trial passes but clearance is marginal.