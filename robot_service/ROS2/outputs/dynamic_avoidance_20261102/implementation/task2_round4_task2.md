# Task2 removal-marker runtime repair

## RED
`python` check before production edit: 2 failures + 2 errors.
- `mark_removal` appended sparse marker; `out[-1]['clearance_m']` KeyError.
- Runtime-like `Audit.save` after `mark_removed` raised same KeyError (CSV/aggregates).
- `visible_confirmed(5.,5.2,4.9)` returned True (future timestamps accepted).
- `track_confirmation` accepted malformed 7-element entry.

## Fix (scripts/test_dynamic_navigation.py only)
- `visible_confirmed`: ages clamped to `0<=age<=window`; future stamps rejected.
- `track_confirmation`: requires `1+5*n` layout (`(len-1)%5==0`, min 6); validates finite stamp/x/y/vx/vy/age.
- `mark_removal`: appends full COPY of last row with `sim_s`/`proxy_sim_s`/`proxy_removed_sim_s` updated, `proxy_present=0`, `proxy_active=0`, `proxy_done=1`. All keys preserved, so CSV writer/abort checks stay valid.
- `Audit.removed` flag: set by `mark_removed`, reset by `attach`, `sample()` returns early once removed (no stale history resurrecting presence).
- `Audit.save`: computes `present=[r for r in outbound if proxy_present!=0]`. Physical/speed aggregates (samples, clearance, gaps, stationary, speeds, proxy travel, contacts, brackets, confirmed-visible count) use `present`; `proactive_metrics` receives all outbound rows including marker so removed-before-pass remains a `pass_deadline` failure.

## GREEN
`python` check: 73 + 10 + 31 tests, all OK. New regressions: future-stamp rejection, track layout validation, marker full-row copy, runtime save-after-removal (metrics.json + valid trajectory.csv, proactive fails, physical samples 30).

Skipped: no scope expansion to tracker refresh/stale-age policy; add when multi-track staleness matters.
