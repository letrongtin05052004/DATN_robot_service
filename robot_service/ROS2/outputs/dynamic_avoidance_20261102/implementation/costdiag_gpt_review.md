# Independent CostDiagCritic review

SPEC: FAIL
QUALITY: FAIL

Read-only review of authoritative `costdiag_brief.md`, `costdiag_review.diff`, current appended wrapper/XML/YAML, native 1.3.13 `cost_critic.cpp`, installed `cost_critic.hpp`, and finish report/check evidence. No source edits, simulation, or agents launched.

## Required findings

1. **P1 — Diagnostic rescan changes native free-point skip semantics.** `predictive_critic.cpp:584` skips in-map center0 only when `possible_collision_cost_ >= 1`. Native 1.3.13 score unconditionally skips any in-map cost<1 before calling `inCollision`. When inflation/circumscribed threshold is <1, wrapper calls footprint checker at free centers parent skipped. It can therefore report an earlier first-hit index/time/category that did not cause native failure. Fix diagnostic condition to unconditional `if (in_map && center_cost == 0) continue;`. Preserve parent delegation and all scoring. Add fixture/check covering threshold<1 + free center so rescan cannot invent this first hit.

2. **P1 — Canonical checker does not validate runtime preflight.** Lead materialized generated checker into canonical `implementation/check_costdiag.py` after finish run; prior finish checks ran only glob discovery probe and cannot validate this script. Current checker `check_package_version` only warns on wrong/missing dpkg version and returns success. Required unexpected version must fail preflight; installed native header match must be recorded/verified. `--live` reads only repository YAML/XML, never live controller params or actual plugin loading. Assert actual live critic list index1, exactly one CostDiagCritic, no CostCritic instance, and all10 approved effective values via read-only ROS params; preserve original values and fail on discrepancy. Verify runtime plugin load rather than XML substring alone. Static YAML also needs exact alias count1 (currently only presence/index checked). Correct report/evidence to actual script and checks.

3. **P1 — Log checker accepts absent/malformed evidence and never checks optimizer-failure coverage.** `parse_diagnostic_lines` accepts empty text, zero headers/histograms/candidates/rasters, and missing live log path. `optimizer_fails` regex expects nonexistent inline `now=` before a non-native failure message; parsed result is never used. Parse actual native optimizer failure log message and ROS prefix timestamp from this workspace/run, correlate every failure with COSTDIAG header within stated bounded same-run tolerance, and fail uncovered events. Allow parent retries to skip subsequent critics as brief requires. Exercise two failure events .11s apart plus missing-header negative case. Fail missing requested live log and missing required diagnostic record types; do not demand details for intentionally throttled headers.

4. **P2 — Required semantic/raster fixtures are ineffective or missing.** Nested footprint polygon breaks `poly=\[([^\]]+)\] hex=...` raster regex, so actual nested polygons parse as zero rasters with no assertion. Synthetic13x13 raster contains only4 bytes yet passes. Parse polygon robustly; assert span<=32 each axis, valid window/span dimensions, exact byte count=span_x*span_y, clipped/incomplete flag and raw254/255 retention. Add positive clipped raster and malformed/missing raster negative cases. Candidate assertion hardcodes dt=.050 and checks only k0; pair candidate with relevant fail header and validate `(k+1)*dt`, original index/step/batch bounds. Check subset_total=ceil(B/8) and category sum. Add in-map center255→unknown and OOM→out-of-map/no-valid-index fixtures, rejecting swapped categories; current fixture has only center254 candidate. Ensure all promised fixtures actually execute; empty parser loops must not pass.

5. **P2 — Full subset first-hit timing distribution is unavailable.** Wrapper records every subset hit internally but emits k/time only for3representatives; category histogram cannot recover requested subset first-hit time distribution. Add bounded per-original-step first-hit count histogram (or equivalent bounded aggregate) alongside existing categories; counts must sum subset hits and use t=(k+1)*dt. Keep polygon/raster limit at current+3representatives,1Hz; do not log full batch or change control/scoring.

## Verified source compliance

- AdamPredictiveCritic class byte-identical to pre-costdiag snapshot. Includes and appended class/export are only C++ scope change.
- `CostCritic::score(data)` invoked exactly once, first and outside diagnostic catch. Parent remains sole cost/fail writer; diagnostics run only enabled+parent fail. No command/score/fail/commit mutations or new TF/map lock. Inherited initialize keeps native weight normalization intact.
- YAML replaces original CostCritic at index1 with one CostDiagCritic and copies approved explicit values; XML exports distinct class in same existing library. Live effective equivalence/plugin load still unverified by current checker.
- Header unthrottled for each fail; details use rewind-aware1s gate with explicit included/omitted status. Parent refreshes map metadata, native helper/unknown policy reused, max_j=floor(S/point_step), k=j*point_step, t_future=(k+1)*dt. First integrated trajectory point correctly future dt, separate current pose t0 stamp/delta.
- Categories use exact center254/255 and separate OOM/other/no-hit. Actual footprint checker score logged; center category is not per-layer provenance. `in_map=0` makes printed OOM coordinates invalid, never queried as costmap cell.
- T0 plus at most3 representative oriented footprint rasters capped32x32, raw hexadecimal bytes preserve254/255, clipped flag explicit; raster does not feed behavior. Footprint polygon/map metadata present.

## Evidence and limits

Finish build log reports successful package build. Finish checks report89 existing tests, zero errors/failures/skips. These do not validate new wrapper requirements: finish run executed discovery probe before canonical generated checker was materialized; current checker also has the validation defects above. Parent delegation/source diff is primary zero-scoring-change evidence; no bit-identical random-run assertion made.

Only3 representatives currently emit first-hit k/time; required bounded timing-distribution correction is finding5. Native all-collision remains sampled-batch failure, not proof route physically impossible; map-layer attribution unresolved.

No Stage B, safety-margin, speed-gate, controller algorithm, or LiDAR policy change authorized by this review. Re-review bounded skip-free/timing fixes and actual corrected checker evidence before accepting wrapper.
