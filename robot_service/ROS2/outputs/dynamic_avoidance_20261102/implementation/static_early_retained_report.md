# Revised retained early body: STOP, timing gate FAIL

Actual revised helper replay produces **9 early-cell samples on 1,955 frames**, maximum **1/frame**, and preserves every original body. Global **291.856** becomes eligible, but **293.020 remains empty under both header-order and bag-order joins**. Claude condition requires both; no trial authorized by this result. Thresholds unchanged.

## Why second opportunity still fails

Exclusion radius is evaluated exactly, without rounded constant: `.4+math.hypot(.27,.26)+.5*math.hypot(.05,.05)` = **0.8101886353391538 m**. Latching track born292.1 is eligible at292.3–292.7 including retained292.4. At292.8, robot distance **.803639125 m** is already below radius, and continues shrinking. Existing `<.4 s` retention therefore cannot rescue second global opportunity. Conditional review's arithmetic assumed geometric exclusion would remain satisfied; replay disproves that assumption.

| Global raw header | Header-order candidate | Bag-order candidate | Required result |
|---|---|---|---|
| 290.843 | 290.8 empty | 290.8 empty | PASS: remains empty |
| 291.856 | 291.8 one early cell | 291.8 one early cell | PASS |
| 293.020 | 293.0 empty | 292.9 empty | **FAIL** |
| 294.089 | 294.0 original latched body | 294.0 original latched body | no early benefit |

No header/subscriber acknowledgment guarantee inferred. Raw costmap `metadata.update_time` was0; these joins reuse captured raw publication/header and body-message record order from `static_box_raw_global_timing.json`, then recompute candidate availability with revised actual helper. Baseline candidate messages were hypothetical. No planner/costmap counterfactual claim.

## Exact existing retention source

`scripts/dynamic_speed_guard.py:196` sets both `last` and `last_center` to current scan time on real center association. Lines223–226 count raw ring support only when `was_moving=True`. Lines230–232 append synthetic history only for that confirmed surface-supported case. For unmatched **non-latched** tracks, line233 is `elif 0<=t-track['last']<.4:updated.append(track)`; no history append and no timestamp refresh. Since non-latched `last==last_center`, proposed age gate exactly reuses existing lifetime. At age>=.4 such track is omitted, absent another real observation. No new hold or extrapolation added.

Actual source Tracker test confirms retained age .3999 with unchanged history length and timestamps; age .4 removes track. Publication helper uses robot pose from exact scan-time base TF in recorded fixture, not last-association pose.

## Gate results

- PASS: actual helper cases age-.01/.3999/.4; finite/missing center stamp; nonfinite x/y; history2; distance.8101/.8102/exact boundary; current robot position; no mutation; latched-first cap with45 clutter tracks.
- PASS: normalize candidate AST by removing helper and reverting one body loop; entire AST equals original source. Tracker, CV, latch, forecast, topic and TTL remain identical.
- PASS: full actual-helper replay of1,955 source-identical tracker frames; old bodies preserved; early age/history/radius/finite assertions; max1 cell/frame; zero early cells outside existing retention.
- PASS: `python3 tests/check_dynamic_scenarios.py`: **137 tests OK**, 8.598s.
- **FAIL: both pre-latch global opportunities must have early latest cloud.** Only first does. Stop; no product trial and no margin/age tuning.

Gemini direct API small helper request attempted with60s timeout; request timed out without response. Local minimum helper then written and checked. Provenance is explicit; no Gemini authorship claimed.

Artifacts: `static_early_retained_candidate.py` (outputs-only full candidate), `static_early_retained_helper.py`, `static_early_retained_candidate.diff`, `static_early_retained_check.py`, `static_early_retained_replay.py`, `static_early_retained_replay.json` (all per-frame counts/distances/ages), `static_early_retained_timing.json`, `static_early_retained_checks.json`. Product untouched by this task.

```bash
python3 outputs/dynamic_avoidance_20261102/implementation/static_early_retained_check.py
python3 outputs/dynamic_avoidance_20261102/implementation/static_early_retained_replay.py
python3 tests/check_dynamic_scenarios.py
```
