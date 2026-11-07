# Audit Lifecycle Final Sealing Report

## Root Cause
After `drain()` completed, `Audit` remained unsealed without a final state flag or frozen snapshot under lock. Late Gazebo transport proxy messages or async sample completions arriving during or after `save()` could mutate `Audit.rows` or record post-cutoff sync failures into `Audit.sync_failures`. Moreover, `drain()` checked only `not pending` and could exit before the proxy history watermark reached `active_cutoff`, creating potential timing races with in-flight proxy telemetry.

## Fix Details
1. **Lifecycle Sealing State**:
   - Initialized `self.sealed = False` in `Audit.__init__` and reset it to `False` in `Audit.attach(...)`.
   - Updated `Audit.drain(cutoff)` to check proxy watermark (`latest >= active_cutoff`) alongside empty pending queue before exiting the drain loop, record undrained samples under lock, and transition `self.sealed = True` under lock.
   - Guarded `_record_sync_failure` and `append_sample` to reject mutations when `self.sealed` is true. Late eligible samples completing during `drain` (before seal) remain accepted; late completions after sealing are rejected.
   - In proxy subscription callback `cb`, ignored incoming messages when `self.sealed` is true.

2. **Atomic Frozen Snapshots**:
   - In `Audit.save(root)`, captured frozen copies under `self.lock`: `frozen_rows`, `frozen_plans`, `frozen_states`, `frozen_guard_states`, `frozen_perception`, and `frozen_sync_failures`.
   - Serialized CSV and computed metrics using the immutable snapshot data.
   - Explicitly reported bounded drain collection deadlines (`drain_sim_deadline_s: 0.20`, `drain_wall_deadline_s: 2.0`) in metrics output.
   - Preserved `mark_removed` and removal acknowledgement tests intact.

3. **Validation**:
   - Added TDD unit fixture `test_audit_seal_lifecycle_and_dataset_stability` in `tests/check_dynamic_scenarios.py`.
   - Verified that sample completion during drain is accepted, post-seal delayed eligible append is rejected, transport callbacks post-seal cause no sync failure mutations, written CSV and JSON metrics reflect the frozen dataset, and `attach()` reopens the audit.
   - Ran regression suite: all 134 tests GREEN.
