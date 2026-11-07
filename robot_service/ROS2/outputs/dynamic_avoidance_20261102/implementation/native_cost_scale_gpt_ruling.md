# Native cost scale — principal review ruling

**Arithmetic confirmed. Mixed-batch mask feasible. Collision-in-bottom-k can justify one controlled collision-cost hypothesis trial after evidence, but does not prove actual optimizer weight mass or failure causality. Current fail-only wrapper task stays unchanged.** No source changes, runtime actions or agents.

## Exact arithmetic / mask limits

Matching1.3.13 native CostCritic initialize normalizes configured weight6 by254. With48steps,point_step1,power1, collision assigns raw1e6 (discarding earlier accumulated point costs), then contribution is:

`1e6 * (6/254) / 48 = 492.1259843`.

Noncollision each sampled point contributes at most critical_cost1000 (raw center costs are<=255), so contribution<=`1000 * 6/254 = 23.62204724`. Thus large clean separation exists for this actual configuration. Before/after **native CostCritic alone**, not cumulative native_pre, identifies mask with threshold halfway to collision contribution (~246.063). Requirements: power1, valid horizon/point_step, effective actual parameters and finite arrays; subtraction precision must be small relative to separation. Refuse classification if unexpected deltas/float precision invalidate gap. Do not use float equality.

Claude's general condition collision_cost>critical_cost*traj_len suffices for theoretical separated ranges but **not always** for proposed half-collision threshold: that threshold additionally needs collision_cost>2*max(critical_cost,255)*traj_len. Both hold here (1e6>96000). If native params change, derive threshold between actual upper free bound and collision contribution instead of assuming half always works. Classifier runtime print bounded free/collision ranges and ambiguity count; do not “prove” classification merely by printing values classified by their own threshold.

Known current native_pre<1e6 screen remains only legacy cumulative-cost screen, not collision test. Finite subtraction can lose native contribution when pre-cost huge, but current CostCritic second after ConstraintCritic makes this less likely; validate actual precision rather than ignore edge case.

## Critic-stage rank is not optimizer weight

Exact `mppi_1_3_13_source/optimizer.cpp:420–454`: after critic manager returns, updateControlSequence **adds** gamma/sigma² control-noise terms from nominal control_sequence multiplied by `(state.cvx-control_sequence.vx)` and angular counterpart (plus lateral for holonomic). Then normalizes costs, exponentiates by temperature and sums sampled **controls cvx/cwz**, not state.vx. Current config gamma.015,temperature.2,iteration_count2.

Therefore Adam-last costs are pre-control-noise costs. Bottom-k and softmax computed there must be labeled **critic-stage rank/mass**, not final MPPI rank/mass. Native mask combined with those costs can establish colliding candidates compete under critic objectives; cannot quantify actual contribution to executed command. Nominal optimizer control_sequence is private/not part CriticData, so exact final correction is not trivially recoverable by last critic alone. Weighted average and subsequent constraints/Savitzky-Golay filtering/sequence offset further distinguish output from minimum-cost sampled rollout. Present source has no post-average collision check before command, but this alone does not establish observed failures came from averaged collisions.

## Minimum next gate — deferred beyond current wrapper

First finish current fail-only raster wrapper/run. Do not expand it in this task. If later mixed-batch evidence is authorized:

1. Native wrapper capture pre/post delta and valid derived mask on **non-failed mixed batches** too; otherwise last Adam never sees native failed batches.
2. Share diagnostic mask within existing same.so using smallest scoped storage keyed to controller/CriticData instance and current invocation; invalidate on each wrapper call/failure/reset, include sequence/dimensions. Same timestamp alone insufficient:2 optimizer iterations may share sim time. Avoid process-wide unkeyed stale mask. No mask writes to scoring.
3. At last Adam log same-invocation bottom-k with **exact costs** for colliding and free competitors, own term decomposition, measured speed and sim time near impending failure. Preserve critic order. Any reported mass is critic-stage only.

**Bottom-k criterion can suffice for one falsifiable parameter trial**, without exact final softmax instrumentation, if validated mask repeatedly shows materially competitive colliding candidates while free alternatives exist and custom cost differences overwhelm native collision increment. Record minimum colliding vs minimum free and bottom-k ranks/cost gaps; mere presence at arbitrary large k is weak and not a causal gate. Mixed n_collide>0 alone does not authorize trial. If free candidates always outrank all collisions by huge cost gap, mask evidence does not support collision-cost hypothesis and trial should not run.

One candidate `collision_cost:1e6→1e9` yields492125.984 native contribution, strengthening this preference without reducing safety margins. Derive/check candidate scale against measured competing critic cost spread; no weight sweep, no choosing successive values after failure. It remains finite preference, not hard collision guarantee. Control-noise correction may reorder, positive outcomes remain empirical, and collision-free sampled controls can still average into unsafe trajectory. “All-collide is exact no-op” is too strong: common additive penalty is mathematically softmax-invariant, but float rounding differs and fail_flag still aborts/reset regardless. Do not promise bit-identical all-collide behavior.

If trial later authorized, change only collision_cost, keep every other algo/config/safety/speed gate fixed; use same bounded opposing scenario, valid audit, physical gap/contact, optimizer-failure/crawl counts and original-route straight-window checks. Reject regression in safety/stalls/failure rate. Success supports cost-scale hypothesis, not proof underlying trajectory-average causality. Restore diagnostic alias/native configuration after decision. Tracker, reference guidance and perception changes remain separate unapproved work.
