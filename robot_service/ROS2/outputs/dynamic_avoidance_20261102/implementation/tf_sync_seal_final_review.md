# Final seal review — remaining lifecycle finding only

**SPEC PASS. QUALITY PASS for remaining seal finding.** Supersedes open finding2 in `tf_sync_lifecycle_final_review.md`; earlier four addressed findings are not reopened. No production edits, no tests rerun, no new audit requirements.

Current source closes original mutation race:

- `sealed=False` initialized and reset inside attach lock together with encounter interval/history reset.
- drain publishes cutoff, keeps collection open while waiting, and checks both no pending samples and proxy watermark>=cutoff before early completion. Otherwise existing bounds end collection: .20 simulated seconds from drain start or2.0 wall seconds, whichever occurs first. These are bounded collection deadlines, not promises to collect arbitrary packets arriving afterward. Metrics explicitly declare both deadlines.
- On drain completion, remaining queued eligible samples become sticky failures and cursor advances under shared lock; same critical section sets sealed=True. Missing/invalid cutoff path records explicit failure then seals.
- Proxy transport callback checks sealed under lock before queue/failure mutation. append_sample checks sealed under lock before row/cursor mutation. _record_sync_failure returns when sealed; all production callers retain outer lock. Therefore post-deadline callback, historical completion and failure recording cannot mutate finalized rows/failures. Valid eligible completion during drain remains allowed until seal.
- save copies rows, plans, states, guard states, perception and failure detail under lock. CSV and physical/proactive/speed metrics use frozen rows and associated copied inputs. Coverage reads same sealed row/failure dataset, so identified late-row CSV/metrics disagreement is closed. Snapshot containers suffice here: reviewed producer callbacks append new records rather than changing previously stored nested records. Removal marker remains explicit main-thread finalization after drain and preserves actual acknowledgement stamp.

Evidence: `gemini_audit_seal_checks.json` final entry exit0,134 tests OK in9.273s. Earlier red entries remain recorded and do not represent final source. New lifecycle fixture covers during-drain append, post-seal row/callback/failure rejection, stable CSV sample count and metrics sample count, declared deadlines and attach reopening. Source guards independently establish post-seal rejection even for a newly delivered eligible stamp above consumed cursor.

Runtime acceptance may proceed. This scoped source/test-evidence PASS makes no claim that dynamic navigation runtime, speed criteria or person scenarios have already passed.
