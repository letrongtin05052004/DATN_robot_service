# Mechanical Fixture Defect Corrections Report

## Summary
Corrected mechanical fixture defects in `tests/check_dynamic_scenarios.py` across audit test cases.
Source code `scripts/test_dynamic_navigation.py` remained unchanged.

## Changes Made
1. **`AuditSynchronization.fake_audit`**:
   - Initialized `cutoff=None`.
   - Initialized `sync_failures=collections.deque(maxlen=100)`.
   - Initialized `scope_failures={'arming':0,'outbound':0,'other':0}`.

2. **`AuditSynchronization.test_queued_overflow_detects_pending_eviction`**:
   - Initialized `cutoff=None`.
   - Initialized `sync_failures=collections.deque(maxlen=100)`.
   - Initialized `scope_failures={'arming':0,'outbound':0,'other':0}`.

3. **`ProxyLifecycle.test_save_without_robot_finish_is_fail_closed_without_crashing`**:
   - Added missing `collections` import.

4. **`RemovalAcknowledgement.audit`**:
   - Added `snapshot=lambda:{'sim_s':1.2}` to mock backend object `a.b` aligned with mock node clock time.

5. **`AuditLifecycleConcurrency.fake_audit`**:
   - Replaced plain list `sync_failures=[]` with `collections.deque(maxlen=100)`.
   - Initialized `scope_failures={'arming':0,'outbound':0,'other':0}`.

6. **`AuditLifecycleConcurrency.test_case1_to_case2_interval_reset`**:
   - Corrected robot/odom bracket interval from `[5.4, 5.6]` (span 0.2s > max allowed bracket 0.15s) to valid bracket `[5.45, 5.55]` (span 0.10s) bracketing proxy at 5.5s with backend snapshot at 5.55s.

## Verification
- Executed `run_check`.
- Ran 133 tests in 3.339s: **OK (133 passed, 0 failures, 0 errors)**.
