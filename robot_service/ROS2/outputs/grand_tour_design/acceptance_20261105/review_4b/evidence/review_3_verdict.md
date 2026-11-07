```text
CHECKPOINT: REVIEW
VERDICT: APPROVE
REVIEWER: Claude Code
MODEL: claude-opus-5-5
REVIEW_ID: grand-tour-review_3
SOURCE: source_manifest_sha256 = 52c80a8a3203ddc9eb3c9a6d38afdc18f4beab63f054c4b9f6df3baed415cd9e (caller-supplied; I did not recompute it)
EVIDENCE_MANIFEST_SHA256: c7ea919b4a7ba0862707e39f66d11647ca013113715922e742b536baba88d150 (caller-supplied; I did not recompute it)
```

**Scope:** this approves the code REVIEW only. All three real rounds are still NOT_RUN. ACCEPTANCE and FINAL are still required.

## CRITERIA

| ID | Status | Evidence |
|---|---|---|
| N1: director checks the remove result and logs failures | PASS | diff 7-13. In `dynamic_scenarios.py:249-260`, `remove` returns `True` only when Gazebo acknowledges the removal, or when the model is confirmed gone after an exception. It returns `False` if the model is missing. `False` now triggers `actor_remove_failed`, which errs on the safe side. |
| N1: auditor needs a confirmed removal before cutting the window | PASS | `removal_evidence` (diff 23-29) is valid only if there is no `remove_failed` and every request has a confirmation at or after it. Otherwise there is no cutoff (`inf`), `people_complete=False` and `validity=False` (diff 39, 48, 73-75). Actors with no removal request stay fully monitored. |
| N1: RED→GREEN on the exact case | PASS (artifact) | `removal_failure_red_green.json`: old overall pass `true`. Current: overall `false`, M2 `false`, and D3 fails with `actor_removal_unconfirmed_or_failed`, `event_validity`, `person_clearance` and `robot_person_contact`. The `remove_failed` mutation adds a real contact after the failed request (diff 109-116) and is in `pytest_step1.log:19`. |
| Fixture stays positive after the N1 change | PASS | The fixture adds `actor_removed` at +0.02 s and stops publishing removed actors (diff 85-93). `test_complete_kinematic_tour_can_pass` still passes (log:13). |
| CW D4 clear predicate | PASS | `grand_tour_metrics.py:211` copies the locked predicate in `test_dynamic_navigation.py:431` exactly (`px<=6.13 or (along>=2.0 and px<7.8)`). It applies only inside `ident=='D4'` with `direction=='cw'`. The block, `yielded`, `sustained_resume`, the yaw limit (π/2) and `locked_balcony` all still bind (lines 214-220). R3's D4 geometry is the original westbound Case 4, stepping in at x=8.0 and walking west to 4.0 (`grand_tour_scenario.py:403-410`). The direction-independent overlay for non-CW rounds is unchanged. No new threshold or exemption. |
| CW RED→GREEN | PASS | `cw_clear_red.log`: `clear_sim_s: None`, so the test FAILS. `cw_clear_green.log`: 1 passed. |
| N2: manifest integrity | PASS (path check only) | All 48 `evidence/*` files plus `criteria.txt` are listed once each. No duplicates, no missing files, no listed paths that don't exist (checked against the snapshot file list). Three hashes I compared match the referenced logs: `pytest_step1`, `regression_green`, and the empty-file hash for `syntax.log`. |
| N3: verification commands match the logs | PASS | pytest ran 23:56:07.43→23:56:31.89 (about 24.5 s), matching "33 passed in 24.24s". Regression: 13 passed. Syntax step: exit 0, empty log. 33 tests = 31 + `remove_failed` + the CW test, which is consistent. |
| Scope: 5 production files + authorized tests | PASS (from diff) | This round changes only `grand_tour_director.py`, `grand_tour_metrics.py` and `tests/test_grand_tour_metrics.py`. |
| Cleanup | PASS (artifact) | `cleanup_before_official.json` shows one ros2-daemon (PID 19478, partition `adam_gt_pilot_234214`). `cleanup_after_pilot.json` shows `owned_processes: []`. |
| B1–B4, M2 tightening, B2 binary/box preservation | PASS (carried over from review_2) | Not reopened. No C++ changes in this diff. |
| M1–M5 and D1–D5 on the 3 consecutive real rounds R1/R2/R3 | NOT_RUN | Left for ACCEPTANCE/FINAL. |
| Global A1/A2/B2 | UNKNOWN | Out of scope. |

## FINDINGS (none block approval)

- **L1 (LOW):** The cutoff is the request time, not the confirmation time. The roughly 20 ms between them is not monitored, which is acceptable once removal is confirmed. Nothing checks that a removed actor stops publishing fresh state. For ACCEPTANCE, please show that each removed actor stops publishing state after `actor_removed` in each real round.
- **L2 (LOW, provenance):** I can't tie `old_snapshot_sha256 b96f…` in `removal_failure_red_green.json` to the review_2 `source_manifest 5977…`. It seems to be a different kind of hash. The JSON is a summary, not raw pytest output. I accept it together with the in-suite `remove_failed` mutation, which shows the GREEN side independently.
- **L3 (LOW):** The event list in `cw_clear_red.log` has no `actor_removed`. That doesn't affect what the RED shows, because the failure is `clear_sim_s: None`.

## LIMITATIONS

- I did not run any commands or compute any hashes. Manifest integrity was checked by path and against the hashes quoted in `verification_commands.json`, not byte by byte.
- I did not reopen the GUI image or unchanged historical source. I did not independently check which `.so` loads at runtime.
- Real Gazebo `remove` behaviour (whether `Boolean.data` is true on success) is only checked by reading the code, not at runtime.

## RATIONALE

All conditions for re-review in review_2 are met:
1. N1 is fixed in both files and has RED→GREEN evidence for the exact case.
2. There are new full pytest and regression logs.
3. The manifest is consistent and the command records match the logs.
4. There are no out-of-scope changes.

The CW fix restores the existing locked criterion only for the geometry it was defined for, so no weak PASS or new threshold was added.

Next step: lock the code and hashes, then run R1, R2 and R3 as three consecutive real rounds with every attempt recorded, before ACCEPTANCE.