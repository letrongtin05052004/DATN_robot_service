# Task1 round9 fix report — stopped-chord map-cardinal snap

## Root cause (from architect, confirmed in code)
Stopped body at encounter start used the raw data.path chord (.95,-.32) from curved Home departure. `passingAxis` normalized that chord and the commit froze it for the whole encounter. Normalized overshoot then measured lateral against the tilted body line, which grows with along distance, steering samples toward the person.

## RED
Added to `src/adam_corridor_controller/test/test_predictive_gap.cpp`:
- `PassingAxis.StoppedChordSnapsToDominantMapCardinal` — (.95,-.32) snaps to map +x; rotated map frames (0, .22, 1.1, π/2, -2.92, π) keep map +x forward and map +y lateral; reversed map chord keeps forward sign.
- `PassingAxis.AmbiguousOrDegenerateStoppedChordRejects` — 1:1 chord returns (0,0), zero tangent returns (0,0).
- `PassingOvershoot.SnappedCardinalKeepsStraightLaneOvershootZero` — straight .75m lane stays 0 across along .5/1.5/3; old tilted chord strictly >0 and grows with along.

Failure before production edits: 2 failures —
```
PassingAxis.StoppedChordSnapsToDominantMapCardinal: home=(0.9477,-0.3192), back=(-0.9806,-0.1961)
PassingAxis.AmbiguousOrDegenerateStoppedChordRejects: ambiguous=(0.7071,0.7071)
Summary: 45 tests, 0 errors, 3 failures
```
(3rd failure counted by ctest was the suite-level failure; 2 test cases failed.)

## Production change (minimal)
`src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp` — `passingAxis` stopped branch:
```cpp
return corridorAxis(-tx,-ty,map_yaw);
```
`corridorAxis` negates oncoming input, so the negative tangent yields the FORWARD cardinal. Ambiguous 1:1 chord falls through to (0,0), which cannot acquire a commit (`cr!=0||sr!=0` gate in caller). Moving branch, threshold .15, zero-tangent guard unchanged. Added explicit code comment plus `ponytail:` ceiling (axis-aligned map cardinal only; upgrade to map-derived path heading if corridors become non-cardinal).

`src/adam_corridor_controller/src/predictive_critic.cpp` — `corridor_axis` lambda now requires the map frame for both branches:
```cpp
if(!axis_frame_ready)return std::array<double,2>{0.,0.};
```
Previously only the moving branch required it; the stopped branch consumes `map_yaw`. Alignment gate, future physical gap, all other costs and moving behavior unchanged.

## GREEN
`colcon build` + `ctest` for `adam_corridor_controller`: `45 tests, 0 errors, 0 failures, 0 skipped`; `test_predictive_gap` 28/28, `test_corridor` 13/13, `test_prediction_layer` 1/1.

No existing test expectations needed relaxing: `StoppedBodyUsesForwardPathTangent` and `TinyVelocityNoiseDoesNotOverridePathTangent` already assert forward +x / +y, which the map-cardinal snap preserves exactly.

## Scope
Only the three owned files touched. No config, robot commands, or Git operations.
