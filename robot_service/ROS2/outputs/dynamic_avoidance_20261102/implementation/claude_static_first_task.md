# Decision: APPROVE, as diagnostic A/B only

First Gemini task: flip `rotate_to_heading_once: true` to `false` in `nav2_iuh_centered.yaml`. Change nothing else: no weights, footprint, collision, accel, `vx_max`, or audit. One-line native change targeting the one confirmed mechanism (stall at 330–345 s: same-goal replan heading error .977 rad, shim cannot re-engage). Cheapest rung that tests a real hypothesis.

Framing: this is **not** a gate fix. Expected outcome is that the strict gate still FAILs, because the box crawl, return turn and false body remain. Success here means one mechanism confirmed or removed, nothing more.

## Precondition (root, before any run)

Runner reported `runtime_controller_parameters:{}`. Without real parameters the A/B cannot be attributed. Root fixes the runner first:

- Dump actual params via `ros2 param dump /controller_server`, covering MPPI and RotationShim, including `rotate_to_heading_once`, `vx_max`, `batch_size`, `time_steps`, `model_dt`.
- Archive the dump per run.
- A run is invalid if the dumped value ≠ the intended arm value.

This is an outputs-only audit fix. It stays in root's lane.

## A/B protocol

- **Arms:** A = current config (`true`). B = `false`. Only diff is that one line. Verify with byte-diff of YAML plus param dump.
- **Runs:** 3 per arm, both directions, same start pose and goals, same sim seed where possible. Interleave A/B/A/B to avoid drift.
- **Per-run cap:** 180 s wall per leg, or the existing goal timeout, whichever comes first.
- **Total budget:** 6 runs, about 40 min. No extension without root sign-off.
- **Bag per run:** existing topics plus `/cmd_vel_smoothed`, `/speed_limit`, `/scan`. Adding `/scan` costs nothing and unblocks the false-body work later.
- **Gate:** unchanged strict gate, scored as-is. Separately score the target metric below.

## Target metric

Episode-1 class stall: heading error >.9 rad AND odom speed <.05 m/s for >5 s, same goal.

- **B passes target:** zero such stalls in all 3 B runs, and A reproduces the stall in ≥1 run.
- **A never reproduces the stall:** result is inconclusive. Do not adopt B on that evidence.

## Kill criteria (abort arm B immediately, revert)

Kill B on any of these:

- New native `fail_flag=1`, or footprint overlapping lethal space, in a run where A had none at the same segment.
- Minimum clearance worse than A's minimum by >.05 m.
- Any collision or contact in sim.
- Mid-route shim in-place rotations causing a moving-speed gate violation count greater than A's. This is the expected risk of `false`: extra shim stops on replans.
- Goal not reached within the cap when A reached it.
- Param dump mismatch. Invalidate the run; do not count it.

No cmd_vel publishing outside nav stack. No physical robot.

## Outcomes

1. **B removes stall, no kill:** keep `false`. Record the accepted tradeoff in the report: extra same-goal shim stops. Proceed to next task.
2. **Partial (stall shortened but present, or stall gone but more shim stops trip gate):** keep A as baseline. Do not iterate shim params (threshold, rotation speed) blind. Go to next task, since MPPI turning away is unexplained and the shim only masks it.
3. **Killed:** revert. Shim is not the lever. Go to next task.

## Next task (any outcome)

Evidence only, no product code:

- Add per-critic score and chosen/candidate trajectory logging for 330–359 s via native MPPI debug publishing (`publish_critics_stats` / trajectories viz, if present in Jazzy build).
- Answer one question: near the box, do collision-valid trajectories with v ≥.3 exist, and which critic beats them?

Gate on the answer:

- **Yes:** Gemini drafts the finite static cruise term on empty-fresh-tracks only, with costmap collision still primary. Code plan only after root review.
- **No:** issue is geometry/costmap inflation, not cost preference. Cruise term rejected.

## Parked (blocked, not first)

- **Return-turn vs 1.5 s grace:** blocked on user answer. Gate stays strict until answered. Do not raise accel.
- **False body at box:** blocked on new raw `/scan` capture, which the A/B bags now provide. No shape or semantic filter until scan evidence exists.

skipped: shim threshold tuning, cruise code, false-body filter. add when: critic logs show cause; scan bag captured; user answers grace question.