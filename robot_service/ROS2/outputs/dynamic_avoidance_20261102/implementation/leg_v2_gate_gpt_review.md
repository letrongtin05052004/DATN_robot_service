# Independent offline v2 gate evaluator review

SPEC: FAIL pending bounded motion-evidence/sign guards below.
QUALITY: PASS for reviewed attribution/truth replay and first-bag evidence; evaluator acceptance incomplete until guards applied.

Read-only review of `claude_leg_replay_ruling.md`, preregistered `leg_center_v2_gate.md` lead interpretation, `check_leg_center_v2.py`, `stopped_scan_leg_v2.json`, actual product body-publication predicate and fixture truth construction. No replay/tests/build/code edits/simulation/agents. Candidate source review/17checks separate; candidate remains unwired.

## Bounded remaining gates

1. Current evaluator must reject tag `motion_crossing` when `crossing_veto_frames==0`, and tag `motion_opposing` when `moving_frames==0`. Lead already preparing these guards. Without them an unrelated local support segment can PASS while requested crossing/motion check never executes. Apply before second-bag judgment; retain evidence counts.

2. Principal explicitly requires **no sign flip on slow movers**. Current sign check runs only inside `abs(old_vy)>.18 and abs(truth_vy)>.18`; a slow old/truth same-sign lateral motion can have opposite-sign new velocity and still PASS moving-vector error tolerance. Add separate slow-sign check using explicitly registered old/truth directional-support predicate before second evaluation. Do not infer it is covered by threshold crossing-veto gate or tune predicate after seeing second result. Same-sign nonzero old/truth lateral values establish direction; zero/no-direction cases must be stated rather than fabricated signs. No filter/product/radius/OLS change needed.

## Source/evidence accepted within registered interpretation

- Coverage uses captured nonstructural retention returns attributed by truth-center distance<=actual proxy collision radius.25. During confirmed OLD body intervals it requires every attributed return covered by NEW radius.4; reports lost OLD-covered returns separately. Product body publication uses was_moving after unchanged>.45motion confirmation, same predicate replayed. Immediate preconfirmation body publication is expressly out of scope and both no-body intervals/fixture limits remain reportable. This is local attributed-return coverage, not whole-body or unseen-surface proof.
- Hard secondary interval410.0–410.4 requires exactly5frames with support/OLD-body evidence; retention417.3/417.4 requires exactly2frames with true presence and retained NEW body within.4. Missing focused times cannot silently pass.
- Nearest truth-associated primary compares born and drop across OLD/NEW. Matched born equality preserves same-frame confirmation age. Candidate uses unchanged raw cluster list, scan order and metadata keyed by tuple identity; evaluator asserts cluster list equality before tracking.
- Truth center and full velocity vector built from bounded<=.20s world-proxy interpolation plus actual odom-base transform/robot pose orientation. Comparison is Euclidean vector error per moving frame, not speed magnitude or old-output identity. Confirmed subset separated from startup estimates. Frame transforms/truth belong offline evaluation only.

## First-bag evidence / limits

Recorded v2 PASS:97coverage frames,1408attributed returns,0uncovered and0previously-covered losses;5secondary+2retention frames;0primary birth differences/drops.15moving frames (10confirmed): full-vector mean error old.165053142→new.126748730; maximum new-minus-old.007122121<.05. Confirmed means.108276154→.072642912. Crossing-veto count0 is honest for this bag; it cannot satisfy required second crossing case.

Fixture reports937frames,5missing initial TFs,99/99exact replayed published-body frames and116transport loss; scan/processed-header intersection/static map snapshot is not lossless replay. No unsupported safety inference from missing data. First-bag v2 learning leakage and original v1 FAIL remain explicitly recorded. First-bag PASS cannot promote candidate; independent second moving+crossing recording required with same candidate/gates, then principal product-trial conditions/full unchanged sim suite. Product remains unchanged.

Stop after two bounded evaluator corrections; no new gate framework or perception tuning requested.
