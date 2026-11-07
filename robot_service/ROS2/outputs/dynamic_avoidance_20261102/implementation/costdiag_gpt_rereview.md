# CostDiagCritic fix-round1 independent re-review

SPEC: FAIL — remaining checker-contract defects below.
QUALITY: FAIL for checker; production wrapper source PASS.

Scope: original five findings plus regressions introduced by their fixes. No source changes, simulation, or build rerun. Reviewed current canonical checker/C++, updated diff, `gemini_costdiag_fix1_sync.md`, and `gemini_costdiag_fix1_checks.json`.

## Production source gate: PASS

Native unconditional in-map free-center skip now matches1.3.13. Added bounded per-original-step `TIME_HIST` covers all subset first hits and retains `(k+1)*dt` interpretation. Adam class byte-identical to pre-wrapper snapshot. Parent score called exactly once first, sole cost/fail writer; no score/control/safety/config changes introduced by fixes. Existing bounded representative rasters/header/detail policy preserved. Source need not change for remaining checker corrections.

## Required bounded checker corrections

1. **P1 — Failure correlation mixes clocks and reuses one header for multiple failures.** Parser compares optimizer ROS prefix timestamp against header payload `now`. Real workspace logs use system epoch prefix and simulation payload: `launch_batchdiag_a.log:308` has prefix1793637056.607566518 and now42.850. New fixture gives both same epoch, hiding failure. Parse/capture FAIL_HEADER prefix timestamp separately (retain payload now for sim alignment), compare optimizer prefix to preceding header prefix in same run/log order, and prevent one header satisfying two distinct optimizer warnings. Multiple parent retry headers may precede one optimizer warning; allow that. Use a fixture with system prefix~1793637056 and payload now~42.850 plus two failures .11s apart; remove second header in a negative fixture and require rejection. Reproducer against current parser: removing second FAIL_HEADER still returns PASS; changing header now to42.850/42.960 makes otherwise valid fixture reject.

2. **P2 — All negative fixtures catch their own failure assertion.** Every `try: function(); assert False; except AssertionError: pass` passes whether function rejects or accepts invalid input. Smallest fix per case: `try: function(); except AssertionError: pass; else: raise AssertionError(message)` (normal multiline Python syntax), or one tiny `expect_rejected` helper with assertion outside catch. Include new two-clock/missing-second-header and missing-candidate/window/bin cases. Preserve runnable check evidence; self-check must fail if expected rejection stops happening.

3. **P2 — Included detail evidence still permits missing candidates and incomplete rasters/timing.** Current parser returns PASS when all CANDIDATE lines are removed, when raster win disagrees with span, and when `TIME_HIST hits=220 bins=[]`. Fix only existing `parse_diagnostic_lines`:
   - For INCLUDED header, require T0 raster by label, candidate count=min(3,collision_hits), and matching unique REP labels/raster for each candidate. Do not require details on OMITTED_THROTTLED headers. Validate existing bounded original k/batch and `(k+1)*dt` checks as now.
   - Enforce window extent/span agreement (with explicit zero-area/OOM allowance), max32 cap, exact bytes. Use MAP_META and transformed polygon/resolution to verify `clipped=1` whenever footprint AABB+1cell is cut by map limits or32cap; otherwise record incomplete witness explicitly. Current fixture's size120x120 with my209 is geometrically invalid; repair fixture metadata/window to reflect intended complete/clipped geometry rather than weakening assertion. This closes original clipped completeness/window requirement.
   - Always compare timing bin sum to hit count, including empty bins; parse strict unique nonnegative k/count pairs, ensure original k in sampled horizon (k%point_step==0, k<floor(S/point_step)*point_step), and reject invalid/duplicate keys. Keep actual histogram output unchanged.

## Closed checker items

Installed dpkg mismatch now fails. Four installed native header hashes checked. Static YAML verifies exactly one alias at index1; live mode reads ROS params and checks ordered critic list plus10approved values. Plugin initialization evidence required for log parse. Nested polygon JSON, cap/hex length, CV trajectory timing and255/OOM category fixture checks now present. These improvements do not resolve the remaining parser/test contract issues above.

## Verification evidence

Fix1 checks file exit0 with6self-check section messages and successful build plus89tests/0errors/0failures/0skips. Positive checks ran; negative-check claims are not reliable due finding2. Reviewer executed only read-only imported parser probes (no ROS/simulation/build): missing all candidates PASS; missing second header PASS; wrong raster window/span PASS; empty timing bins PASS; real two-clock fixture incorrectly REJECT. These are bounded direct evidence for remaining contract failures.

Source gate PASS allows root to collect one bounded native-wrapper run while checker-only fixes proceed. No live-validation PASS or complete diagnostic acceptance until corrected checker and its positive/negative cases pass. No Stage B or safety/speed changes authorized.
