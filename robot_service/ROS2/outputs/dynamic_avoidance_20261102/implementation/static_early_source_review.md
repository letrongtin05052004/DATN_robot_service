# Independent early-body offline source review

SPEC: PASS — bounded offline candidate
QUALITY: PASS — candidate source and counterexample checks
PRODUCT/TRIAL APPROVAL: NOT GIVEN

Read `claude_static_envelope_decision.md`, `static_early_candidate.diff`, actual candidate/helper, `check_static_early_body.py`, root RED/GREEN results, raw early comparison and original tracker/layer source. No product edits, test execution, simulation or actions. Root's actual RED/GREEN execution cited as evidence; no independent run claimed.

## Source compliance

- Only added helper and body publication loop differ. Actual check restores that loop and removes helper, then compares complete AST to production with exactly one loop substitution required. This substantiates unchanged tracker associations, CV payload/IDs, latch, forecast, cap, topic and TTL logic; comparison is no longer vacuous glob/incorrect path.
- Latched list preserves original order and occupies cap first. Thus original first40 latched bodies remain first40 even with45 early clutter candidates. Existing behavior with>40 latched bodies remains unchanged. Checks include clutter-before-latched ordering, not only easy latched-first input.
- Early tracks require `last_center==t` plus history>=3 and finite x/y. Original tracker appends synthetic surface-retention history only for already-latched tracks, so unlatched history count represents actual cluster associations; retained stale unlatched tracks cannot publish early until current center observed again.
- Early exclusion uses strict distance>.4+hypot(.27,.26)=.7748332963m, covering orientation-independent padded footprint circumscribed radius plus .4m body disc. This corrects unsafe rounded.75m illustration. Boundary checks reject.76m, exact radius and infinity; admit.78m. `ponytail:` states fixed-footprint ceiling and upgrade path.
- Nonfinite early candidates excluded. Latched selection untouched, relying on existing finite LiDAR/tracker boundary. No new mutation of track fields or references.

## Offline evidence and limits

1955 frames:1948 with no early additions,7 with one extra early cell, maximum1/frame. Raw fixture reports all original body sets preserved and CV unchanged by construction. First eligible near-box transient291.7; first eligible track that later latches292.3 versus original latch293.7. These are distinct facts; do not label291.7 as persistent identity.

Candidate has zero early cells292.9–293.6; last early cell292.8 is absent before293.7 latch. Full body coverage therefore not continuous. Seven extra cell samples measure publication changes, not semantic precision, planner reaction or guaranteed native-failure prevention. Exact unchanged layer may retain prior message only until replaced; comparison does not establish obstacle coverage between messages.

Radius proof covers ideal disc versus current footprint at publication time. It does not prove rasterized cell-edge clearance, future robot movement during message/layer latency, global/local inflation effects or safe controller trajectory. No costmap/planner replay evaluated. Those limits do not block offline source approval; they prohibit treating source approval as product safety/trial approval.

No additional bounded offline source fix required. Candidate remains outputs-only/unwired. Shim YAML restoration is separate rollback; no shim adoption implied. Any later product trial needs separate decision and measured speed/clearance/native-failure evidence.
