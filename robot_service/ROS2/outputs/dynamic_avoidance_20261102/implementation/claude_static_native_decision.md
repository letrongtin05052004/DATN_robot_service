**Verdict: APPROVED, bounded, diagnostic-only, with five corrections below.** Native evidence holds. Wrapper scope is correct. No YAML telemetry key.

**Corrections (required before Gemini implements):**

1. **Native early-return makes mask UNKNOWN.** Jazzy `CostCritic::score` returns before any collision loop when the critic is disabled. Check the installed body for any other early exit before the loop (goal-proximity gating). On any such path, the map cache was not refreshed by this call, so the replay mask is stale. Detect it: no native checked points, or replicate the same guard condition read-only. Then log `mask=UNKNOWN reason=native_skipped`. Never mark candidates valid from a stale cache.

2. **Match the native collision branch exactly.** Read the installed `cost_critic.cpp`/`.hpp` for 1.3.13. Do not paraphrase "skip in-map zero center cost" from memory.
   - Native reads the center cost via the cached costmap pointer.
   - It passes that cost into `inCollision(cost, x, y, theta)`.
   - Footprint is checked only when `consider_footprint_` holds and the cost is at least `possible_collision_cost_` (or `possible_collision_cost_ < 1`).
   - INSCRIBED counts as a collision only when footprint is not considered.
   - NO_INFORMATION counts as a collision only when `!is_tracking_unknown_`.

   Call the inherited `inCollision` with the identical cost argument. Log `consider_footprint_`, `possible_collision_cost_`, and `is_tracking_unknown_` once per summary. If a member is private rather than protected in 1.3.13, compile fails. Then stop and report; no `#define private public` hacks.

3. **Locking.** controller_server already holds the costmap mutex across `computeVelocityCommands`, and `score` runs inside it. The replay must take **no** lock. State this in a code comment. Add an assert-free sanity line: log the costmap `getSizeInCellsX/Y` and resolution once, so a resize between ticks is visible.

4. **Copy cost only on the logging tick.** Do the `data.costs` pre-copy and the replay only when the 1 Hz gate fires. Off-tick