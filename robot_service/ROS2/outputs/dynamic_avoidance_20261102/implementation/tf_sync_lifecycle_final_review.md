# Audit lifecycle final review — five existing findings only

**SPEC: NOT FULLY ADDRESSED. QUALITY: NOT PASS.** Four findings addressed; original finalization/sealing finding remains partially open. Scope only current Audit lifecycle fixes and corresponding fixtures; no navigation/classifier review, no code edits, no tests rerun. `gemini_audit_fixtures_checks.json` contains two exit0 records, each133 tests OK. Green evidence is acknowledged; fixtures do not cover remaining interleaving below.

| Existing finding | Verdict | Current evidence |
|---|---|---|
| 1. attach interval reset | Addressed | `scripts/test_dynamic_navigation.py:468–475` resets robot_finish_sim_s, outbound_start, cutoff and encounter histories/failure counters together under shared lock. New lifecycle fixture checks consecutive attachments and second encounter row phase. |
| 2. cutoff and seal | Partially addressed; blocker below | drain/remove_proxy set cutoff under lock; sample selection and append reject timestamps above cutoff. Actual removal acknowledgement remains intact. No final sealed state or stable row/failure snapshot exists after drain. |
| 3. atomic cursor / expired in-flight sample | Addressed for identified race | drain failure+cursor updates share lock; append checks cursor under same lock, rejects already consumed stamp, and uses max. Old completion cannot roll back cursor, duplicate consumed row or resurrect row explicitly failed by drain. Existing new fixture simulates timeout then late completion. |
| 4. save without finish | Addressed for identified active-outbound path | save now captures backend snapshot/current node clock even when robot_finish_sim_s absent and calls bounded drain; new fixture verifies queued tail becomes explicit failure. drain rejects missing/nonfinite cutoff instead of infinity. If no end source exists, coverage fails closed with end failure; no fabricated time. Save still shares final sealing blocker in finding2. |
| 5. bounded sticky failures | Addressed | deque(maxlen=100) bounds detail storage; fixed arming/outbound/other counters retain outbound failure when detail deque rolls over. Counters reset per attach and coverage checks outbound count independently. |

## Remaining original blocker: no final seal after drain

`drain` ends at lines510–514 after consuming only proxy records currently present. `append_sample` lines536–550 checks removed, cutoff and cursor, but permits any future row with `last_sample < stamp <= cutoff`. `save` lines702–708 serializes live rows, then derives metrics from live rows again; no lock-held seal/snapshot makes these one stable dataset. Proxy subscription lines479–484 also continues appending/recording failures after drain.

Concrete admissible interleaving:

1. Last consumed proxy is1.00; finish/cutoff1.10. Proxy1.05 has not arrived yet.
2. drain sees no pending queue and returns. Audit is not removed; save begins writing trajectory.
3. Delayed Gazebo transport callback supplies proxy1.05. This is within cutoff and above cursor. Timer obtains valid historical robot/odom/TF and append_sample accepts it.
4. CSV/metrics may observe different row sets depending on scheduling; failure collection can likewise change after drain. No post-cutoff timestamp is required for this race.

This is the earlier explicit requirement to seal/snapshot after drain, not a new acceptance requirement. Current `test_post_cutoff_inflight_append_rejected` exercises only stamp>cutoff. Cursor fixture exercises a stamp already present and consumed by timeout. Neither excludes newly delivered eligible stamp after drain returns.

Minimum remaining repair: finish drain under shared lock by transitioning audit into sealed state (reset on attach), rejecting later sample/failure mutation for finalized interval, and serialize stable finalized rows/failures. Preserve allowed late historical completion during bounded drain; do not invent rows or shift removal acknowledgement. A late-delivery-after-drain fixture should prove final dataset does not change. Removal marker remains an intentional main-thread finalization operation after draining.

## Lock check

`_record_sync_failure` deliberately takes no inner lock. All current production call sites (proxy callback, drain, and sample error branches) already hold `self.lock`. Removing nested lock avoids deadlock with non-reentrant Lock and introduces no new unguarded call site in reviewed production code. Unit fixture direct calls occur serially. Cursor reads outside lock may select stale work, but locked append/consume recheck handles the specific identified rollback/duplicate race; this does not replace missing final seal.
