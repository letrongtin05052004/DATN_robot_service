# Task 4 — Backend request timeout/retry

## Files
- `scripts/manual_room_test.py`
- `tests/check_manual_room_test.py`

## RED
Command: `run_check python`
Exit: `1`
```
ERROR: test_lost_requests_timeout_retry_and_late_replies_ignored
AttributeError: 'dict' object has no attribute 'add'
Ran 32 tests, FAILED (errors=1)
```
Cause: `Backend.requesting` was a `set`; lost futures were never removed/retried.

## Fix
- `requesting` changed to `{key: (start_wall, future)}`.
- `probe()` expires pending requests after `3.0` wall seconds using `time.monotonic()`, pops before `client.remove_pending_request(future)`.
- Timed-out map/state invalidates `map_verified` / `states[key]` fail-closed.
- Retry occurs in same probe after expiry.
- Map/lifecycle callbacks verify pending future identity, ignore late old futures, and pop only matching entries.
- No helper classes, dependencies, config, robot/goal changes.

## GREEN
Command: `run_check python`
Exit: `0`
```
Ran 32 tests in 1.117s
OK
```
Existing 31 checks preserved; new probe timeout/retry/late-reply test added.
