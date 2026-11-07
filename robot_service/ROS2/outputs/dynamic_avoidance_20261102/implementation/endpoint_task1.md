# Task1 — Critic gain repair: observed-body lane deficit

## Scope
Owned files only:
- `src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp`
- `src/adam_corridor_controller/src/predictive_critic.cpp`
- `src/adam_corridor_controller/test/test_predictive_gap.cpp`

No config, no robot commands, no Git, no other file writes.

## Root cause (from architect fix instructions)
Robot stopped at lateral .665 vs lane .80: shortfall .135m. Endpoint side term was unnormalized squared distance `35*.135² = .64`, negligible beside PathFollow's ~10, so the sample preferred to stay inside. At .665 the physical gap is .105m, against the .10m critical cliff (min actual .0775).

## TDD RED
Added `TEST(PassingOvershoot,ObservedDeficitNormalizesShortfallFromLane)` asserting:
- `.665` lateral on `.80` lane → `.54` normalized units and `35*.54² = 10.206`
- at-lane `.80` and beyond-lane `.865` → `0`
- mirrored negative side → `.54` (`.665` mirror)
- rotated frame `{0,.22,1.1,-2.92}` at along `{.5,2.,4.}` → `.54` (rotation/along invariance)
- degenerate zero axis stays finite

`run_check cpp` → exit 2, `error: 'passingObservedDeficit' was not declared in this scope` (compile-level RED confirmed).

## GREEN
`predictive_gap.hpp`: new helper next to the other normalized side terms.

```cpp
inline double passingObservedDeficit(double dx,double dy,double cr,double sr,double side,double lane=.75){
 // ponytail: fixed .25m scale; parameterize only if width profiles need it.
 return std::max(0.,lane-side*(-sr*dx+cr*dy))/.25;
}
```

`.25m` scale: `.135m` shortfall = `.54` units → squared term `10.206`, same order as PathFollow.

`predictive_critic.cpp` endpoint term replaced:

```cpp
const double deficit=adam_corridor_controller::passingObservedDeficit(
  data.trajectories.x(b,steps-1)-px,data.trajectories.y(b,steps-1)-py,cr,sr,side,preferred_distances[pi]);
side_cost+=side_weight_*deficit*deficit;
```

Deleted now-unused locals `future`, `ex`, `ey`, `lateral`.

Unchanged per instruction:
- observed body reference `(trajEnd - px, trajEnd - py)`, not FUTURE-extrapolated body
- `side_weight_ = 35`, `heading_weight_ = 12`
- heading blend per-step still uses future positions
- physical gap cost `predictedGap` still uses future elapsed time
- overshoot term still `passingObservedOvershoot` on current observed line
- all gates, commits, `passingCorridor`, `reuseCommit`, collision flag, velocity commands

## Verification
`run_check cpp`: build OK, all suites pass — 46 tests, 0 errors, 0 failures, 0 skipped.
- `test_predictive_gap`: 29 passed (includes new deficit test)
- `test_corridor`: 13 passed
- `test_prediction_layer`: 1 passed

## Runtime expectation
On the `.665`-lateral sample the side term rises from `.64` to `10.206` on a `.80` lane, so the critic now pays as much for staying narrow as PathFollow pays for the lane deviation — the shim should commit to the full `.80` lane instead of stalling at gap `.105` near the `.10` cliff.

## Skipped / upgrade path
`ponytail:` fixed `.25m` deficit scale; parameterize only if width profiles (narrow corridors, wider lanes) need a different normalization.
