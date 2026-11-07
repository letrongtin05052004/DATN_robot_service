# Independent static speed audit runner review

SPEC: FAIL
QUALITY: FAIL

Before-motion scoped review of `static_speed_runner.diff`, current runner, preregistered gate/setup, original `live/static_same_bt_probe.py`, and unchanged `scripts/test_dynamic_navigation.py::speed_audit`. No product edits, simulation/actions, or tests run. py_compile reported by lead only verifies syntax.

## Complete bounded fix list

1. **P1 — Command association can create false in-place-turn exemption.** `on_odom` calculates freshness as callback clock-now minus last command receipt, then assigns that command to odom header timestamp. Delayed sample at t10 can inherit turn command received at10.3 with callbacknow10.3, falsely exempting stationary/crawl row10 as in_place_turn. Retain short receipt-stamped `/cmd_vel_nav` history; associate latest command with receipt time<=odom stamp and odomstamp−commandstamp<=.15. No future command allowed. If none, keep nav_v/nav_w=None (conservative no turn exemption). Record chosen command timestamp/age or unavailable reason. Twist has no header, so this is explicitly receipt-time evidence, not fabricated publish time. No change to speed_audit or exemptions.

2. **P1 — Odom timestamp/frame contract not validated; coverage can accept invalid sequence.** Save header.frame_id/child_frame_id and enforce actual `/odom` contract (`odom` with known base_footprint, or explicitly verified compatible base child). Stamp finite/positive and not future relative callback clock; samples per leg strictly increasing with no duplicate/backward timestamps. Validate finite planar twist before conversion. An invalid frame/stamp/order/twist must preserve raw record+error and make leg evidence invalid, not silently drop sample or let negative dt/head/tail pass. For coverage require completed explicit start/end and finite0<=head/tail<=.15,0<each gap<=.15; do not let a clock rewind/backlog reordering satisfy maxgap upper bound. Preserve post-goal settle exclusion and goal-send→result bounds.

3. **P2 — Required raw error evidence discarded.** Exact-stamped TF lookup is correct, but `except Exception: missing_tf=True` drops exception detail and failed row conversion. Save leg/sample stamp, exception type/message and row association for every extraction error; report raw odom rows (including rejected ones), leg boundaries and per-leg error list in speed artifact. Any error invalidates coverage even if other rows bridge<=.15. Current missing_tf bool may remain summary, not sole evidence. Ensure audit/save failure cannot erase earlier raw evidence: bounded finalization should retain collected raw rows/errors with all_speed_pass=false, then cleanup. No new generic framework.

4. **P2 — Add one small runnable check for collector/coverage logic before motion.** Nontrivial new collection/evidence path has no runnable check. Extract actual minimal production helpers/AST blocks, not copied alternate predicates. Assert delayed odom cannot use future turn command; prior command within.15 accepted and stale/absent=>None; wrongframe/future/duplicate/backward/nonfinite sample makes coverage invalid; normal head/tail/gap boundary passes while>.15 or TF error fails; both legs required. One tiny assert script enough; no new test framework, ROS run or speed_audit edits. Existing speed_audit itself unchanged and already exercised separately.

## Already correct / preserve

Measured planar speed derives from odom twist, row time from header stamp. Postprocessing looks up exact stamped map→base_footprint TF (not latest) with1000s cache, derives map pose/goal distance, and uses map-frame global path. Both outbound and Home audited. Existing speed_audit imported verbatim with events=(): strict steady.3–.6/straight.5–.6 for>=3s unchanged; no box/conflict/brake exemptions added. Missing nav evidence remains conservative. Final pass requires COMPLETED plus existing avoidance and both legs' coverage+audit. Product/control/YAML untouched by proposed runner.

Current exact TF/map path design and conservative gate are sound; above bounded evidence fixes required before goals. No causal speed/avoidance result claimed. No tuning or acceptance relaxation authorized.
