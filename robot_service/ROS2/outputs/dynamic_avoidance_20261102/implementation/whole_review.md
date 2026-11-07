# Whole-change source review

Verdict: CHANGES_REQUIRED (audit fail-closed coverage; no new controller source blocker found).

Scope: eight files listed in current_hashes.json and current_implementation.diff. Read-only production review. No simulator control, no production edits, no runtime PASS claim.

## Finding: P1 — telemetry loss can leave encounter PASS

`scripts/test_dynamic_navigation.py:322-329` silently stops adding samples if proxy telemetry ends or interpolation stops producing valid rows. The encounter loop (`:433-450`) checks cached proxy contact count and last clearance but never their age. `Audit.save()` (`:348-361`) records `max_sample_gap_sim_s` without a coverage verdict; `avoidance_pass` (`:454`) does not require telemetry coverage through encounter completion.

Concrete case: proactive shift/pass and at least 3 seconds of valid straight coverage occur; proxy telemetry then disappears while robot continues to goal. All saved metrics retain their earlier PASS values, and Nav2 SUCCEEDED can make the case PASS despite the unobserved tail. An internal telemetry gap followed by recovery similarly hides any speed/clearance violation inside the gap. The scan processing fraction does not establish proxy/contact coverage.

Minimal correction: gate encounter PASS on synchronized audit coverage, including internal gaps and final sample age against encounter-end simulation time while proxy is present. Explicit removal terminates required proxy coverage at its recorded timestamp; do not treat missing telemetry as removal. Add regression fixtures where previously passing data has an internal gap or stale tail; both must fail the coverage gate.

## Other reviewed behavior

- Invalid/malformed track payloads never enter new critic data; finite/layout/frame/confirmation/speed gates and TTL remain. Passing commits clear on stale global data, rewind and goal changes.
- Matched commit preserves frozen cardinal axis and revalidates lane; all-blocked lane disables preference. Acquisition keeps crossing rejection and stopped forward-cardinal fallback.
- Observed-line deficit/overshoot affect finite preference only. Future physical gap scoring retains velocity and age extrapolation; CostCritic collision handling and CollisionMonitor remain intact.
- Guard asymmetric-corner test change retains bounded nonzero face lengths before division; imminent .001 cap remains. Steering caps do not force a minimum speed.
- Config keeps reverse/deceleration/goal and independent collision controls; no VelocityDeadbandCritic was added.
- Removal marker preserves CSV fields, present-only aggregate filtering and sampling stop; removed object cannot produce a later proactive pass.

## Evidence and limits

SHA-256 verification: all eight actual files match current_hashes.json.

Lead reports four-package build, 63 colcon tests with zero failures, Python 150 with two skipped. This review did not rerun those suites.

Known runtime failures remain separate: round11 clearance .0775/speed FAIL; static round11 clearance .04/Home 205 transient false box track. Latest deficit gain requires runtime verification. No completion verdict is given.
