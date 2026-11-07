# Independent static native diagnostic source review

SPEC: PASS — bounded diagnostic capture
QUALITY: PASS — source review plus actual helper/build evidence

Read final `static_native_review.diff`, actual helper/CostDiag wrapper, installed1.3.13 collision header/native scorer and actual test source. Verified `static_native_green.log` contains STATIC_NATIVE_HELPER_PASS and STAGE_A_DIAG_REGRESSION_PASS; `static_native_build.log` records successful package build14.3s. No edits, independent test execution or goals.

## Verified

- Parent `CostCritic::score(data)` remains unconditional exactly once, outside diagnostic catches. Pre-copy exceptions cannot suppress native score; native exceptions retain propagation. Off1Hz tick no copy/replay. First/rewound finite time logs; malformed/nonfinite clock does not replay. Existing Adam and failure telemetry preserved by worker comparison.
- Replay covers every batch. Same native floor(S/stride), float geometry, cached map index/cost, OOM255, in-map cost<1 skip and inherited `inCollision`. Thus protected footprint/INSCRIBED/unknown behavior preserved without duplicated algorithm. Native near_goal changes preference only, no collision-loop skip. Disabled critic yields UNKNOWN/native_skipped. No nested map lock; native controller holds mutex across scoring.
- Shape/finite/dt/stride checks conservatively return UNKNOWN. All geometry finite validation is stronger than native sampled loop and never changes native inputs. Speed arrays exclude measured column0; signed reverse preserved. Tail initialized at tail start, not vx1; first/tail windows clamp correctly. Ramp test demonstrates slowfirst/fasttail; logs separate vx1, first1s, horizon reach and tail. Labels identify sampled-point validity and post-Cost cumulative, not final optimizer score.
- Only diagnostic locals plus cadence/sequence state written. Original costs, fail_flag, velocity tensors, trajectory tensors, controller parameters untouched outside native parent. Cost snapshots invocation-local. Deterministic representative minima preserve lowest index on ties; empty categories NONE. No source behavior blocker found.

## Evidence limits / capture conditions

Executed new tests cover actual extracted helper, cadence/rewind, ramp/reverse/floatthreshold, stride floor, first-hit collision call count, invalid geometry/speed/dt/stride and short windows. Wrapper parent-once/free-center routing checked by source assertions and independent source review. No native footprint/OOM fixture or bitwise costs/fail_flag equivalence harness executed. Therefore nonmutation/exact collision semantics are source-established, not claimed experimentally bitwise verified. Root accepted bounded helper+source+build verification for this capture.

Diagnostic replay adds CPU/log work; successful build cannot certify bounded live latency or identical stochastic trajectory. Existing elapsed_ms reports capture/replay time excluding parent score, though it precedes representative log output. Use preregistered capture stop criteria for control-rate regression and native failures. Raw log must corroborate actual loaded parameters/library and both idle/near-box low-speed batches before interpreting results.

Zero first-step fast counts at low measured speed are expected under acceleration limits. Zero fast-tail count means absence in sampled batch, not physical infeasibility proof. Post-Cost ranking cannot explain later goal/path contributions or weighted MPPI selected command. Current summary reports tail.50 count (not all.50 variants); sufficient to establish horizon fast sample existence without inventing full per-critic observability.

Approval limited to diagnostic source and preregistered bounded evidence capture. No navigation speed fix or final acceptance claimed.

## Scoped pointer-identity correction

SPEC: PASS
QUALITY: PASS for corrected source; valid live diagnostic still required

First live attempt produced shape=0/UNKNOWN for all batches. Prior review missed that xtensor native expression `costs += std::move(repulsive_cost) * scale` may replace storage while preserving batch indices. Pointer identity was invalid diagnostic guard, not evidence of trajectory mismatch. Initial live attempt therefore supplies no collision-feasibility conclusion.

Corrected source removes before-pointer capture/equality only; pre costs copied by index, all rank/B/S/cost-size/pre-size guards remain. Native score call and arithmetic unchanged. Native source performs elementwise per-batch addition, so old/new index association remains valid across reallocation.

Actual installed xtensor fixture extracts production shape expression, verifies native-style expression reallocates, checks all three indexed deltas, and rejects wrong vx horizon / wrong cost batch size. RED log fails shape assertion with old identity guard; GREEN logs both helper/regression PASS. Successful refreshed package build15.6s verified from pointer logs. This closes demonstrated runtime diagnostic defect without weakening dimensional validation.

Approval permits fresh preregistered diagnostic attempt only. Do not certify usable evidence until actual first summaries show shape=1 and appropriately known mask counts; investigate any continuing UNKNOWN before interpreting fast feasibility. Existing latency and native-fixture verification limits remain.
