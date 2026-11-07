# Scalar failure / .40 probe plan review

**SPEC: conditional PASS for one bounded geometric-heuristic experiment with strict unchanged gates; not an established fix. QUALITY: plan needs minimal corrections below before code.** Read-only review; no edits/build/tests/actions. Keep Claude principal; no classifier/weight changes. Source prior89 checks acknowledged, not rerun.

## Valid geometry, limited inference

Padded rectangle half-extents.27/.26 have circumradius hypot(.27,.26)=.3748333. Adding.025 half of current.05m cell gives.3998333, so .40 bounds continuous rotated corner axial extent plus that axial half-cell allowance. This bound holds every orientation; no need claim guidance capped45° (actual atan2 deficit/.80 can exceed45° if deficit>.80). This is valid extent arithmetic, not footprint-collision equivalence.

Native3-representative raster evidence proves future wall-row collision while current footprint253 noncolliding. It does not prove exactly which preceding probe approved failing state or that wider point stencil eliminates failing samples. Current probe has9 points (3×3); proposed still9, larger spacing.

**Critical limitation:** nine samples at±.40/0 do not check entire .80square or swept footprint. They can miss obstacle cells between points. New stencil does not contain old ±.30/±.28 sample positions, so a cell rejected before can become unsampled/accepted afterward. Thus this is not mathematically conservative superset and cannot be described “without safety reduction” solely from larger extent. Native collision/gap/CM remain unchanged, but guidance lane acceptance can weaken on some cell patterns. Half-cell.025 allowance is axial-grid-wall heuristic, not general rotated cell geometry proof.

For tested straight wall raster, a .40 transverse sample is plausibly more likely to veto wallward target, yet body-side .40 sample is likewise more likely to veto lane and drop guidance/cruise. This is known failure mode to evaluate, not reason to relax speed criterion. Old never-deeper ratchet remains.

## Minimal corrections / implementation contract

- Keep collision_cost1e6 rollback. State 1e9 trial **associated with startup crawl in one run**, not proven cause. Startup prior raw valid0/no heading does not justify custom heading fix. Fixed auditor grace anchor is first valid speed row+1.5, not automatically goal acceptance; read actual first sample before alleging anomaly. No new startup exception or1.5 adjustment absent existing spec authorization.
- No new test file/executable/CMake. Add focused regression to existing `test/test_predictive_gap.cpp`, using production extent/helper. Record RED with old .30 longitudinal/.28 transverse, GREEN.40; verify both axis projections using analytic hypot bound (or dense yaw sample plus exact maximizing orientation), not loop that quietly skips45° endpoint.
- Test claim narrowly: new extent covers rectangle corner envelope for fixed footprint/res. Include existing recorded straight-wall grid example showing old stencil misses upper wall row and candidate .40 sample catches it **at specified lane/pose**. Must not fabricate logged probe center: use known recorded anchor/lane values and label reconstruction. If actual query location unavailable, extent test alone is arithmetic and runtime remains experiment.
- Document sparse-stencil limitation. If task insists on provably retaining all previous guidance rejection cases, retain old nine sample checks as well as new envelope points (extra fixed queries), or use native footprint boundary predicate. That is a principal choice, not silently claim new nine points are superset. No generic planner/config abstraction required.
- Comment fixed footprint/res ceiling, upgrade when either changes. All physical costs, native checker, body radius, tracker, goal gates and downstream chain unchanged. Do not invoke helper to change cost values or direct controls.

## Runtime gate / stop

One same baseline opposing run with prior diagnostics, unchanged strict speed and original-route gate; goal/Home/proactive/audit/contact PASS, native failure burst absent, record physical gap against approved existing threshold and baseline. Proposed .2766 gate needs stated provenance; do not quietly reduce accepted safety target. No need require straight duration >=previous15.129s if binding spec only>=3s; still report measured difference. This avoids adding arbitrary acceptance requirements.

If all lanes invalid/crawl, native failures persist, side/gap worsens, or startup speed still fails, report FAIL and stop; no weights or threshold tuning. Even passing one run supports tested heuristic only; stopped/crossing/static remain before general claim. No product acceptance from arithmetic gtest alone.
