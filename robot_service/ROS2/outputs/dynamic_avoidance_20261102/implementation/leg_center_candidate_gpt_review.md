# Offline leg-center candidate review

**SPEC FAIL. QUALITY FAIL.** Outputs-only candidate remains unwired from production, correctly matching offline scope. No product edits/tests/replays run by reviewer. Fix list below is complete for reviewed brief; no broad redesign requested.

## 1. Compensated OLS history / separate raw evidence — blocker

Candidate Tracker appends `(t,x,y)` raw center to track['points'] BEFORE computing compensation, then publishes cx/cy only in track['x']/['y']. OLS still regresses raw pair/single jitter. This does not implement principal intent “compensated observations enter unchanged1s OLS/EMA.5”; raw is also not separately stored as required. Result report's exactly zero velocity difference old/new is consistent with this code, not proof compensated OLS preserves real motion.

Minimum repair: preserve raw observation first in explicit track['raw']=(t,raw_x,raw_y) (and leg metadata if needed for replay), perform raw association under existing .40 gate using previous track state; compute compensation from previous timestamp/predicted compensated center BEFORE updating last/history; append `(t,cx,cy)` to points once, update last/last_center and publish same compensated center. Leave existing OLS window,EMA coefficients,association thresholds,retention and born formulas unchanged. Avoid accidental dt0 from moving append/last assignments; retain previous timestamp explicitly. Raw fallback means cx/cy equals raw and raw evidence remains exact. Tests must inspect history and raw on a genuinely compensated frame, not just returned center.

## 2. Malformed metadata fallback — blocker

`meta.get` is called for any non-None object; list/string raises. `math.isfinite` on nonnumeric tuple members raises TypeError. clusters set_meta likewise assumes mutable dict. This violates required malformed→raw fallback, not observation loss/crash.

Minimum repair: optional metadata accepted only with intended dict shape; invalid outer object behaves absent. Require1or2 coordinate pairs, finite numeric nonbool members BEFORE arithmetic/isfinite, pair offset<=.16. Preserve conflict sentinelNone. Invalid metadata must not record a new pair or compensate/drop observation. Add direct malformed outer and string/None/bool coordinate cases to existing check; no new validation framework.

## 3. Checks insufficient for claimed invariants — fix within current file

- Fast alternating test does assert compensated y, good; add assertion compensated history/raw and warmed velocity accuracy/sign through alternation, so raw-history implementation fails behaviorally.
- Slow.16 test uses only pairs for.6s and vx>.06, which allows severe flattening and never exercises compensation. Warm beyond OLS1s window/EMA settling, alternate pair/single, compare known.16 slope or unchanged baseline with stated small tolerance; preserve sign and near-threshold movement behavior. Existing principal .05 velocity delta gate applies to measured replay, not permission to lose.10m/s in synthetic known-speed case.
- Crossing test only pairs; exercise single compensation after pair warmup and require transverse component remain>.18 and near known motion, not merely API path.
- `test_metadata_generation` can pass empty centers. Require expected nonempty branch and exact pair/single metadata correspondence. Sorting test only asserts len2; establish distinct offsets per person then reverse order/single measurements, assert correct compensated per-track centers and IDs/born. None-conflict case should assert raw center and no compensation/history contamination, not x-only (compensation affects y).
- “future” test name has no future pair timestamp fixture; add future-memory raw fallback using existing internal fixture setup. Retain expired/rewind/new-single checks. Raw containment test alone passes even completely uncompensated output; also assert expected center before containment.

API-only RED (`unexpected keyword argument meta`) establishes missing extension, not behavioral RED for center/history/OLS algorithm. Keep it honestly labeled. After above fixes, targeted new behavioral checks must fail old/raw-history candidate and pass corrected candidate; no new framework/file needed.

## Replay interpretation after fix only

Current published-center improvement is useful but velocity/birth conclusions come from wrong-history candidate. Re-run the ONE already-scoped comparison only after fixes/checks; preserve transport loss/missing TF limitations. No production wiring, old144.8 causal proof, or body-safety claim follows. Required unchanged formulas do not imply unchanged outputs; inspect OLS movement/crossing deltas and association effects from corrected history. Raw leg containment remains local evidence, not whole-person envelope guarantee.
