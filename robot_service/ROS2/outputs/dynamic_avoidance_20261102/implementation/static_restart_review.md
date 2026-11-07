# Independent post-turn restart gate review

SPEC: PASS
QUALITY: PASS

Bounded read-only review of `static_restart_gate.diff`, actual `speed_audit`, new `RestartSpeedAudit` checks and runner integration. No edits, test execution, simulation or goals. Lead reports signature-only RED with two behavioral failures, then137tests GREEN plus collector checks PASS; independent review verified code/test semantics, not execution.

- Existing call sites retain restart_grace=0, preserving old gate behavior. Option validated as finite numeric0–1.5 inclusive; bool rejected.
- New grace arms only on existing near-zero measured/commanded translation turn predicate plus finite measured angular speed magnitude>.05 matching commanded rotation direction. Missing/zero/opposite angular evidence cannot arm it. Command-receipt association already independently reviewed; runner records actual odom angular.z as angular_speed_rps.
- Grace applies only after last qualifying measured turn sample, strictly0<elapsed<1.5. Ordinary stop, MPPI recovery or low-speed translation cannot extend timer. New genuine turn can create new bounded restart. Per-call state resets across legs. Collector rejects backward/duplicate/future timestamps and invalidates coverage, so clock rewind cannot produce accepted evidence.
- Overspeed remains unconditional, including restart window. Crawl and straight lower-bound exemptions apply only inside finite window; restart samples do not count toward required3s straight cruise. Box crawl outside measured turn window remains failure.
- Checks cover opt-in/default difference, missing angular evidence, strict1.5s deadline, plain stop outside window, overspeed inside window and invalid grace values. Source directly enforces same-direction angular condition; no independent blocker found.

Runner changes only evidence capture and explicit gate opt-in. Existing in-place-turn exemption itself remains unchanged; new measured angular condition governs only added restart grace. Angular nonfinite/missing conservatively prevents new grace. Previous exact-boundary/frame/coverage and finalization approval remains applicable.

Current A process loaded before angular collection/gate integration per lead evidence. Its old-gate result remains diagnostic baseline, never final new-gate acceptance. Final acceptance requires fresh collector process with actual angular samples, exact leg coverage, both directions and recorded restart labels, plus existing avoidance/clearance checks. This gate review does not claim robot meets speed requirements.
