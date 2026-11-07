Regression written: `tests/check_invalid_ceiling.py`.

RED execution evidence:
```
check: /tmp/tmpba5e00c6/check.cpp:67: int main(): Assertion `r[0]>0. && r[1]==0. && r[2]==0. && r[3]>0.' failed.
subprocess.CalledProcessError: Command '['/tmp/tmpba5e00c6/check']' died with <Signals.SIGABRT: 6>.
```

Fix applied:
- Reused invalid committed track keep committed side and distance.
- Retain only overshoot ceiling on invalid commit.
- Suppress deficit, heading, and cruise attraction when track invalid.
- No YAML, weight, or geometry changes.

GREEN execution evidence:
```
100% tests passed, 0 tests failed out of 3
Total Test time (real) = 0.94 sec
Summary: 1 package finished [1.11s]
Summary: 90 tests, 0 errors, 0 failures, 0 skipped
```

Fix verified. Ready for Gazebo run review.