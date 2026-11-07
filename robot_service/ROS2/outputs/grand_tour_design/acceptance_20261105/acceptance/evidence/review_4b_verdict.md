```text
CHECKPOINT: REVIEW
VERDICT: APPROVE
REVIEWER: Claude Code
MODEL: claude-opus-5-5
REVIEW_ID: grand-tour-review_4b
SOURCE: source_manifest_sha256 = a02a893d03c1c889718557cccc6f30ba1a257488ef624dc2d1fb4aca6afe0924 (caller-supplied; not recomputed)
EVIDENCE_MANIFEST_SHA256: 653d25de8340c84773b1d031d48c47c62bbd80f02316c06fe46fb59ececab228 (caller-supplied; not recomputed)
```

**Scope:** This approves the code REVIEW only, for the incremental diff from review_3. No acceptance is claimed. R1, R2 and R3 are NOT_RUN. Attempt 10 is recorded as FAIL at P01, with R2 and R3 NOT_RUN.

## CRITERIA

| ID | Status | Evidence |
|---|---|---|
| F1: RED on the old approved source | PASS | The isolated replay exits 1, as expected (00:08:58.64→00:08:58.96). The log shows `AssertionError not raised` at `tests/test_grand_tour_scenario.py:55`. That is the correct RED: old `validate` accepted a goal placed at D2's spawn. The old source SHA `5c2c…` and the log SHA `02e5…` are supplied. The live source was not swapped. |
| F1: GREEN | PASS | pytest exits 0 with 34 passed (33 from review_3 plus the new test). Regression: 13 passed. Syntax check: exit 0, empty log (the hash is the empty-file SHA, which is consistent). |
| F2: change to P01 coordinates | PASS (owner-authorized) | The user's verbatim decision at 00:10:15 covers P01 only. D2 spawn, the boxes, the YAML, the `.so` files and all thresholds stay fixed. The diff touches only `CHECKPOINTS_CCW[0].x` (-2.0 → -3.5), plus validator and test code. |
| F2: no locked metric keyed to P01 coordinates | PASS (as stated, consistent with diff) | The diff contains no metric, window or threshold edits. The fixture follows `cp['x']` instead of a hard-coded -2. The order of events is preserved: on a westbound pass the robot reaches D2 (x=-2) before P01 (x=-3.5), so D2's trigger is now reachable. That fixes the attempt-10 root cause. |
| F3: D2 full-route clearance to the new goal | PASS | The numbers are geometrically consistent. In R1 and R2, the distance between P01 and the spawn is 1.5 m. Subtracting the 0.27 m footprint half-length and the 0.25 m actor radius gives 0.98 m. D2 then moves east, away from the goal. In R3, the distance to P09_CW_North is 2.0 m, giving 1.48 m. D2 then moves west, away from the goal. |
| F3: validator rule semantics | PASS | The validator checks the initial waypoint for every checkpoint against every actor. It does not relax any existing rule. Only stationary initial occupancy is newly guaranteed. Transient crossings, such as D4 by design, are correctly left alone. |
| F4: `validate(generate_scenario(r))` for r=1,2,3 | PASS (summary artifact) | A JSON summary shows all three PASS. The full suite independently exercises generation. |
| F5: P01 footprint to S2 box edge | PASS | Clearance is 2.03 m in R1 and 1.907 m in R2, both at least 0.10 m. This is consistent with the existing `abs(box.x+2) >= 3.5` constraint. In R3 it is N/A, since there is no P01 in the CW list. |
| Scope: 5 production files; locked YAML, two `.so` files and 8 boxes unchanged | PASS (from diff) | This round changes only `scripts/grand_tour_scenario.py` and two test files. |
| M1–M5 and D1–D5 on 3 consecutive real rounds | NOT_RUN | Deferred to ACCEPTANCE. |
| Global A1/A2/B2 | UNKNOWN | Out of scope. |

## FINDINGS (none block approval)

- **L4 (LOW): footprint and margin constants.** `size=[.54,.53]` and the `.10` margin are inline literals in `grand_tour_scenario.py:~585`. Under the current geometry they only add strictness, so they don't block. At ACCEPTANCE, please cite their locked source: the robot footprint and the existing box-clearance margin.
- **L5 (LOW): stationary end positions not validated.** The validator checks only initial positions. Each actor's final dwell position is also stationary, for example D2 parked at (6.5, 11.025) in R1 and R2 and at (-8.0, 11.025) in R3 until t=60. These are not checked against checkpoints. From the numbers given, D2's R1/R2 dwell is about 1.0 m from a home footprint at (8.0, 10.5). Its R3 dwell lies on the corridor the robot uses, as an obstruction by design. Neither occupies a checkpoint as far as I can tell, but I could not see the full CW checkpoint list. For ACCEPTANCE, please report the clearance from each actor's final dwell to every checkpoint in the round. Also show the removal confirmation, as asked in carry-over item L1.
- **L6 (LOW, provenance):** I cannot tie old source SHA `5c2c…` to review_3's `source_manifest 52c8…`, because they are different kinds of hash. The 34-pass GREEN run (00:03:54) predates the RED replay and the user decision. That is consistent with the claim that nothing changed afterwards, but I cannot verify that the tested bytes match manifest `a02a…`.
- **Process note:** Attempt 10 was frozen on the pre-repair source. A new freeze must be taken on `a02a…`, with L0 recomputed and preregistered. The three consecutive rounds R1, R2 and R3 must all start after that freeze, and every attempt must be listed.

## LIMITATIONS

- Tools were disabled. I read no files, ran no commands and computed no hashes. Everything above is based on the inline records only.
- The full `grand_tour_scenario.py`, the CW checkpoint list, `segment_box_clearance` and the raw logs for F3, F4 and F5 were not visible. The geometry was checked only by arithmetic against the supplied numbers.
- The runtime `.so` mapping is shown for attempt 10 only. It is not re-proven for future runs.
- The owner's decision is accepted as a supplied record. It is not verified as a signature.

## RATIONALE

F1–F5 are satisfied:
- The new rule has a valid RED on the exact old source and GREEN on the repair.
- The P01 move is explicitly owner-authorized and limited to P01.
- The diff leaves locked thresholds, metrics, boxes, the YAML and the binaries untouched.
- The supplied geometry is internally consistent and removes the occupied-goal failure from attempt 10 without weakening any criterion.

Remaining items are LOW and belong to ACCEPTANCE. Next step: freeze `a02a…`, then run R1, R2 and R3 consecutively with every attempt recorded.