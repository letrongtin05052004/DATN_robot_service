# Task1 Cruise Crossing-Veto Fix

## Problem
Stopped body could acquire passing commit before crossing trigger. Once velocity crossed .35, `passingCorridor(committed=true)` ignored classification, so a valid passing commit alone enabled cruise. Another oncoming/crossing track could not deactivate it.

## Change
- `predictive_gap.hpp`: added pure helper
  `crossingAhead(rx,ry,px,py,vx,vy,tx,ty)`.
  Path chord normalized; front in [-.30,4.5], abs(path lateral position)<=1.1,
  abs(path lateral velocity)>.18 => true. Minimal finite validation; zero/non-finite chord => false. Helper returns bool only.
- `predictive_critic.cpp`: after the passing scan and outside the batch loop, scan ALL tracks for `crossing_veto` (OR, no break after passing found). Runtime uses age-compensated body position and current velocity. `cruiseActive` signature unchanged; called with `passing && !crossing_veto`.
- Existing passing OR condition for preferred valid tracks unchanged. Existing fixed-target/safety helpers untouched. Native hard-collision/physical gap unchanged; no speed force.

## TDD
RED (before helper): `test_predictive_gap.cpp` failed to compile with 3 new `CruiseVeto` tests referencing undeclared `crossingAhead` (exit 2).

GREEN (`run_check cpp`): 56 tests, 0 errors, 0 failures. `test_predictive_gap` 39/39 pass; `test_corridor` 13/13; `test_prediction_layer` 1/1.

New tests:
1. `CruiseVeto.StoppedBodyIsNotCrossingAndGatedCruiseStaysOff` — stopped front 2m not veto; committed passingCorridor true after vy=.35 but crossingAhead true; gate false; opposite vy=-.35 vetoes; true passing alone still enables cruise.
2. `CruiseVeto.IgnoresAlongAxisBehindWideAndDegenerateBodies` — following vx=-.3 no; front<-.3 no; offset 1.2m no; front 4.6m no; zero axis no; NaN axis/body no.
3. `CruiseVeto.AnyTrackVetoesEvenAfterPassingSubjectFound` — OR logic over two tracks (oncoming pass + crossing veto) keeps cruise OFF; helper reused, no helper-only assertion.

## Known Limit
Threshold .18 matches existing classifier. Slow lateral crossing <~.15 remains covered by native gap/braking safety, not claimed universal.
