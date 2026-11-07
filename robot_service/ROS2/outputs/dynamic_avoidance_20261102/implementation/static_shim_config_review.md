# Static shim configuration review

SPEC: PASS — diagnostic candidate only
QUALITY: PASS — one-line native configuration change

Read `static_shim.diff`, actual YAML and `claude_static_first_task.md`. Actual `rotate_to_heading_once:false` matches approved candidate; documented diff changes only true→false. Adjacent .50/.15 angular thresholds, .4 turn velocity, .8 angular acceleration, terminal shim, closed-loop and simulation horizon remain unchanged. No test required for trivial config line; no simulation/actions performed.

Native reference `RotationShimController::setPlan` sets `path_updated_` to true on every replan when false, enabling heading reassessment for same-goal path. Targets confirmed missing shim recovery mechanism; does not establish why MPPI turns away or resolve box crawl / false body / restart ramp. No strict-speed PASS claimed.

Current active baseline still has loaded true per lead evidence; source false affects future launch only. A/B attribution requires per-run actual controller dump proving intended arm and byte-diff isolation before run. Architect's repeat/kill/clearance criteria apply. Candidate review approves configuration for diagnostic evaluation, not adoption or final navigation acceptance. User's newly approved turn-restart grace supersedes parked question in older architect note; its gate implementation needs separate review.
