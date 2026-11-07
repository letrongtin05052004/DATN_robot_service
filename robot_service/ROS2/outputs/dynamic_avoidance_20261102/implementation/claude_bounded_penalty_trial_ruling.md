**Ruling: APPROVED.** Bounded single-parameter A/B. Mask work deleted, not paused.

**Why approve**
- 450 lines unloaded, unaccepted, 2h fix loop. Sunk cost, not asset. Deletion lowers risk.
- One reversible scalar falsifies faster than any diagnostic. Cheapest rung that holds.
- Masked-competitive gate was my method choice, not user constraint. **Explicitly dropped for this experiment only.**
- Hypothesis (cost hierarchy: 1e6 normalized to ~492 is outcompeted by heading ~300 + def ~900, below critical gap 200k) stays **unproven**. PASS shows effect, not cause.

**Stated limits (record verbatim)**
- Collision flag geometry unchanged. Extra penalty only pushes colliding samples down when free samples exist.
- Weighted mean still gives no guarantee. CM remains the safety layer.
- Not a sweep, not deployment, not a physical claim.

**Preconditions (do in order)**
1. Delete entire unfinished mask addition.
2. Restore pre-mask validated native wrapper as an exact file snapshot. Verify with `diff` or hash against the known-good copy, and expect zero delta.
3. Keep the already-PASS CostDiag and the original Adam untouched.
4. Re-source fresh. Confirm audits 89, 134/32 PASS before the trial. If any audit fails, abort. The baseline is not reproduced.
5. Write the gate below into the log **before** launching the trial.

**Change:** `collision_cost: 1e6 → 1e9`. Nothing else: geometry, CM, physical limits, CV, all other weights, LiDAR-only input, and same algorithms stay identical. No vx_min forcing, no new sensors, no safety margin relaxation.

**Hard gate (pre-written, all must hold)**
| Check | Baseline | Pass |
|---|---|---|
| Native fails | 3 | **0** |
| Strict speed | PASS | PASS |
| goalHome proactive coverage / no contacts | PASS | PASS |
| gap | 0.2766 | **≥ 0.25** (hard). Also report vs baseline−0.03 = 0.2466; 0.25 dominates |
| NaN/inf/degenerate weights in cost or softmax | none | none |

Report but do not gate: crawl min (baseline 0.2588), straight (baseline 15.129). Existing acceptance is unchanged and not weakened.

Watch item: 1e9 can saturate the exponent in the weight normalization. If the min-cost shift is absent, all-colliding batches may underflow. Any NaN means FAIL.

**On FAIL**
1. Restore `collision_cost` to 1e6 immediately.
2. Re-verify the snapshot hash.
3. No second weight tune. Return raw evidence: fail list, speed, gap, coverage logs.
4. Hypothesis is falsified for this scalar. Escalate to the root lead for the next method decision.

**On PASS**
1. Repeat stopped, crossing, and static with the same single change.
2. Then repeat the opposing direction(s) to check variance.
3. Every run must clear the full gate. A single fail counts as FAIL and follows the FAIL procedure above.
4. Only then claim "1e9 meets gate in sim". Still claim no causality and no guarantee.

**Skipped:** mask diagnostic, causal proof, sweep. Add only if PASS later needs explaining or FAIL needs a next hypothesis.