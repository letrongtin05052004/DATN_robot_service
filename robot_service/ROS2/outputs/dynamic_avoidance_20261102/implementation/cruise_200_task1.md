# Task1 fix report: cruise calibration + crossing-veto frame

## Target + weight + sign
- `cruiseDeficitSq` target `.35` -> **`.40` m/s** (`x=max(0,(.40-vx)/.40)`, squared, SIGNED: reverse deficit > stop).
- Critic cruise weight **`100` -> `200`** (`200.*mean(cruiseDeficitSq(state.vx))`).
- Numbers: v=.10 -> 112.5; v=.30 -> 12.5; v=.35 -> 3.125; v=.40/.50 -> 0; stop -> 200 (<< 200200 critical gap term); samples 0,.40,.40,.40 -> 50.

## Crossing veto sign / frame (ROOT errata)
- Score now defaults `bool crossing_veto=true` (fail closed).
- If `axis_frame_ready`: `va=corridorAxis(-path_tx,-path_ty,map_yaw)` — **forward vector, NOT negated**. Verified `corridorAxis(-.95,-.32,0)==(+1,0)`.
- `va` zero (ambiguous 1:1 chord) => veto stays true. Else veto=false, then ANY track `crossingAhead(...,va[0],va[1])` => true.
- Same map-cardinal snap as passing classification; no passing/OR gate changes; `cruiseActive` path-chord heading alignment unchanged; missing TF => axis not ready => cruise off (and veto fail-closed).

## TDD
- RED first: added `CruiseObjective.ControlledCalibrationTarget40Weight200` and `CruiseVeto.CardinalSnapSharesPassingAxisFrame`; observed both fail (target .35 output 102.04/4.08/0 vs 112.5/12.5/3.125).
- Updated existing `CruiseObjective.DeficitSquaredIsSignedAndBounded` expectations to intended .40/200. No cases deleted.
- Adjustment: raw curved chord (.8,.6) fake-crossing case uses body 1 m ahead (at 2 m the raw-frame lateral exceeded 1.1 m corridor width, masking the sign/rotation effect).
- GREEN: `colcon test` 58 tests, 0 failures (test_predictive_gap 41 passed).

## Scope
Only hpp (target), cpp (weight + veto frame), existing test file. No flags/params/new files/deps. Safety body/hard physical thresholds untouched.
