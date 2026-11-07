# Next task: T1, outputs-only branch and track replay at 1912.0–1912.35

**Inputs.** Raw bag, exact pipeline (already reproduces 133/133 published bodies). No product edits, no tuning, no sim.

**Precondition.** Replayed published centers at 1912.1, 1912.2 and 1912.3 must equal `speed_guard_states.json` within 1e-9. On mismatch, stop and report replay non-identity only. No conclusions.

**Per scan in window (every processed scan, not only the three states):**
1. Scan stamp, TF stamp used, laser origin. Mark any transport-lost or TF-missing frame inside the window.
2. Segmentation: every `part` near the body (within 1.0 m of the 1912.1 center). Report index range, n, whether downsampled to 40, and `rectangular_corner` result.
3. Branch taken per part, in exact precedence:
   - 3-point circle leg (`.045<r<.10`)
   - body arc (`.12<r<.40`, concave flag)
   - `leg_surfaces` returning 2 (pair) or 1 (single, with remaining/part ratio)
   - `.22` proxy fallback (both candidate centers, chosen one, residual)
   - rejected
4. Leg pairing: the `legs` list, pair distances, which legs paired, which became single groups.
5. `groups` before and after `near_structure`, with tuple identity.
6. Tracker:
   - residual sort order
   - candidates suppressed by the `.42` rule
   - association `options` (d, track index) and winner
   - new-track births
   - surface-retention path taken (`matches` count)
   - 25-point history, OLS raw vx/vy, EMA vx/vy, published (x, y, vx, vy, age)
7. Delta of published center versus previous scan. Decompose into along-track and lateral components relative to body velocity.

**Lethal cell (61,54) provenance at 1912.274:**
- Static/structure layer value at the cell.
- Raw obstacle-layer marks: any raw scan return inside the cell or within its inflation reach, with return index and timestamp.
- Body-layer disk: which published center was the last one received before the costmap update stamp, if the update stamp is logged.
- If per-layer rasters or update stamps are absent, report "source not recoverable". Keep the "geometrically sufficient" claim only. No exclusivity claim.

**Allowed verdict labels (pick exactly one per transition):**
- `PAIR→SINGLE`: the shift equals pair midpoint minus single leg center.
- `SINGLE→SINGLE_OTHER_LEG`
- `ARC/PROXY_FALLBACK`: includes `.22` side choice.
- `BODY_ARC`
- `ASSOCIATION_SWITCH`: different track or newborn.
- `RETENTION_PATH`
- `UNRESOLVED`

The ~.086 m lateral shift is consistent with half of the leg spacing in `PAIR→SINGLE`. That is a hypothesis to test, not a result.

**Stop criteria for T1:**
- Replay non-identical: stop.
- Label `UNRESOLVED` or `ASSOCIATION_SWITCH`: stop, report. No fix proposal from this event.
- Lethal source not recoverable: the fix can be motivated only by the published-center discontinuity, not by "the cause of 1912.274".

# If T1 confirms single-leg bias (`PAIR→SINGLE` or `SINGLE→SINGLE_OTHER_LEG`)

The rejected path was compensation, meaning a synthetic offset toward an inferred body center. Do not reopen it.

**Minimum algorithm-preserving direction: branch-transition observation hold, not offset.**
- When a track confirmed from a pair receives a single-leg observation, do not use that observation to update the published position or the OLS history.
- Treat the frame like the existing ≤.4 s gap: keep the last pair center and the existing velocity, using current retention semantics.
- If the single-leg-only run exceeds .4 s, accept single-leg centers as now (raw, unchanged).
- Leave unchanged: Smac, RotationShim, MPPI, smoother, CM, radii, the OLS 1 s / EMA .5 formula, the `.42`/`.40` association gates, and the speed caps.
- Added state: one per-track flag recording the last observation branch. Clusters must expose the branch (pair, single, arc, proxy) as metadata, which matches the existing `meta` wiring pattern.

This adds no position math. It only drops a known-biased observation for at most .4 s. It is still a perception change, so it faces the same gates. Accepting it "on rationale" would be a relabel.

# Acceptance (pre-register before any run, unchanged v2 gates, no v3)

**Offline, all 3 existing recordings plus 1 new recording.** v2 gates 1–6 are applied verbatim, including the sign gate. A sign failure is a FAIL even when truth is near zero. Additional gates for this candidate:
- **Transition jumps.** At every `PAIR→SINGLE` frame, |published lateral jump| for the new version must be ≤ that of the old version, and the old-version jump must be ≥.05 m to count. Report the count.
- **Hold-frame coverage.** Raw coverage gate 1 must also hold on hold frames, with no uncovered raw leg return.
- **Hold length.** Hold frames per track must not exceed .4 s. Count violations; must be 0.
- **1912.274 recheck.** Run native T0 replay with new published centers and the same logged footprint. Reported as diagnostic only, not as pass evidence, because costmap timing is counterfactual.

**Sim, only after offline PASS:**
- GPT scoped source review PASS.
- 17 existing checks GREEN.
- Full suite (static, opposing, stopped, crossing, removal) × repeats.
- Speed: .3–.6 steady, .