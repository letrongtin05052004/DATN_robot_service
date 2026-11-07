# Task2 repair report

Owned files only; no sim control, no YAML, no new dependencies.

## RED
`tests/check_dynamic_scenarios.py` added failing tests first: `ImportError: cannot import name 'mark_removal'` plus new behavior tests in `AvoidanceMetrics`, `SpeedAudit`, `VisibilityConfirmation`, `ProxyLifecycle`, then intermediate failures (`removed_at` derived from legacy rows, `proxy_active` pop no longer flagged).

## GREEN (minimal repair, scripts/test_dynamic_navigation.py)
1. Presence != motion: rows now carry `proxy_present` (1 while attached) and a removal marker row (`proxy_present=0`, `proxy_removed_sim_s`, phase copied). `proactive_metrics` gates onset/shift/pass on `present` (explicit `proxy_present`; legacy fallback `proxy_active OR proxy_done`), breaks at first `removal marker sim_s`, so stopped person (`active=0,done=1,present=1`) still establishes onset and passes, removed person can never be counted as passed. Contact checks use observed (present) rows so marker rows do not fake `data`.
2. In-place turn exemption now requires `abs(nav_v)<=.03 AND measured speed_mps<=.03`; reverse `nav_v=-.2` and move-despite-turn both classify as crawl.
3. Remove branch: `rpc.call('remove',...); active_model=None; audit.mark_removed(proxy['sim_s']); entry['removed_after_s']=proxy['elapsed']` — stale model name cleared first, correct elapsed key, marker uses sim timestamp, no detach before `audit.save`.
4. Visibility: `Audit` records `scan_hit_sim_s` per scan message when proxy scan hits>0 using existing scan audit geometry only (no groundtruth). New subscription `/dynamic_obstacle_tracks` (`Float64MultiArray`, contract `stamp,x,y,vx,vy,confirmation_age`) keeps latest confirmed stamp with `age>=.45` and speed `<=1.5`; position never feeds metrics. Row gets `confirmed_visible = visible_confirmed(sim_s, scan_hit_sim_s, track_sim_s)` (scan age `<=.3`, track age `<=.6`). `proactive_metrics` defaults missing `confirmed_visible` to True (backward compat) but explicit False rejects shift before visibility; onset/baseline start only on confirmed rows, so `initial_reference` stays the map plan before confirmed onset. Saved metrics expose `confirmed_visible_samples`.

## GREEN result
`python` check: 69/69 + 10/10 + 31/31 OK.

skipped: contact-monitor state snapshot at attach (reviewer marked optional, out of scope), add when transient-local prior state must survive attach.
skipped: multi-proxy track-identity attribution; `/dynamic_obstacle_tracks` global list is treated as "some confirmed track fresh", so confirmation is per-encounter, not per-proxy — valid for the single-proxy fixtures only. Add when concurrent proxies must be told apart.
