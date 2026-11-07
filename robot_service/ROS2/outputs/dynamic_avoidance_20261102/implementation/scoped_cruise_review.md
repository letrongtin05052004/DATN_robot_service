## Verdict: PASS. No blockers found in static review.

### Verified against code
- **`crossingAhead`** (hpp 92-102): uses path-chord frame with `front∈[-.30,4.5]`, `|lateral|<=1.1`, and `|v_lat|>.18`. It returns false on non-finite input or a chord shorter than 1e-6. It does not depend on commit state, classification, or `preferred_valid`, so the veto stands on its own.
- **Veto scan** (cpp 160-166): ORs over all `tracks`. The `break` fires only after the veto is already true, which is correct. The old stopped-then-crossing gap is closed. A committed subject with `committed=true` skips the speed branch in `passingCorridor`, but `crossingAhead` still sees its raw `p[2],p[3]`.
- **Cruise gate** (cpp 169-170): `cruiseActive(passing&&!crossing_veto, goal_dist, cos(yaw0), sin(yaw0), path_t)`. It is evaluated once per cycle, outside the batch loop. The goal distance must exceed 1.4 m, and heading·chord must exceed .7. All non-finite inputs are rejected.
- **Cruise cost** (cpp 246-251): `100*mean(cruiseDeficitSq(state.vx(b,i)))`.
  - Deficit is signed: `max(0,(.35-vx)/.35)²`. Reverse costs more than a stop.
  - NaN maps to 1.
  - There is no hard vmin and no clamp on commands.
  - A stop costs 100, well below the 200200 critical gap and the 1e6 CostCritic.
- **Untouched paths:** `gap_cost`, `predictedGap`, `predictivePenalty`, and the deficit/heading/overshoot terms are unchanged by this diff. The cruise term only adds to `data.costs(b)`, and no collision flag is overridden.
- **Debug `terms`:** stored separately. The `static_cast<float>(side_cost+gap_cost+cruise_cost)` sum order stays single.

### Non-blocking notes
1. **Vacuous assertion, test L461:** `cruiseActive(passing&&!veto,10.,1.,0.,-1.,0.)` uses heading +x against chord -x. It is false for alignment reasons regardless of the veto. Fix: use heading `-1.,0.`, so the veto alone drives the false result.
2. **False veto on curved-start chord:** with the tilted chord `(.95,-.32)`, an oncoming body moving at ≥~.56 m/s along map x has a chord-lateral component above .18, so it vetoes cruise. This is conservative (cruise off, stop allowed) and not a safety issue. If runtime shows lost cruise on Home departure, compute the veto in the snapped cardinal frame instead.
3. **Hardcoded cruise weight:** `100.` and `.35` are not ROS params. Each has a `ponytail:` comment, which is acceptable.
4. **`M_PI`:** POSIX-only. Fine for a ROS Linux build; it would need `_USE_MATH_DEFINES` on MSVC.

Expected 56/56 GREEN depends on colcon output. There is no runtime claim here.