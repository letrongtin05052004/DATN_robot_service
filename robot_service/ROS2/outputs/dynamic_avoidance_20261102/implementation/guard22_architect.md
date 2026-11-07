**Why .61 trips it.** `own_miss` = perpendicular distance from robot to body's velocity line = `|dx*vy - dy*vx|/speed`. It swings with heading, not just position.

- Baseline: lateral offset ≈.52, vy≈0. Miss ≈.52·cos(small) + drift ≈ .70. No trigger.
- Sim119: lateral .44 (an .08 leg/facet jump) and vy +.10 toward robot. Line tilts atan(.10/.364)≈15°. With front ≈.66 the miss drops by about .66·sin15°≈.17 more. Result ≈.60, which is under .55 with noise. Trigger fires.
- Actual geometry at that instant: front ≈.16, lateral ≈.78, rectangle gap ≈.22. That is above critical .10, and true gap was .27. Nothing physical was imminent.
- `closest` (robot moving) was .604. Only the stopped-robot forecast said danger. The two forecasts disagreed, and the disagreement is the signal.

**Minimal bounded step.** Keep the .55, .80, crossing branch, OLS/EMA and lane .80. Split `imminent_close_body` into three cases:

1. **Physical now:** rectangle gap (same .27/.26/.30 model as `predictedGap`) < .10 critical. Stop immediately, no debounce.
2. **Both forecasts agree:** `own_miss<.55` and `closest<.55`. Stop immediately.
3. **Own-only forecast:** stop only if the same track also flagged on the previous scan within .25 s. Otherwise apply `close_steer` .35 this frame. Note .35 is still braking, not release.

Cost: at most one scan period of delay, and only for case 3. At ~1 m/s closing that is ≤.25 m inside a .80 gate that is already above the .67 envelope. Real oncoming danger reaches case 1 or 2 without delay. Collision monitor and footprint stay independent. This is not a guarantee.

```python
def risk_limit(robot,velocity,tracks,corridor_yaw=None,t=None,pending=None):
    ...
        elif distance<.80 and 0<own_t<1.5 and own_miss<.55:
            front_abs=abs(front);lat=abs(-s*dx+c*dy)
            gap_now=math.hypot(max(front_abs-.27,0.),max(lat-.26,0.))-.30
            key=None if t is None else round(t-age,3)  # born time = track id
            # ponytail: one-scan debounce only when the stopped-robot forecast
            # disagrees with the moving-robot forecast and nothing is physical yet.
            # Upgrade: track innovation gating if real oncoming stops are delayed.
            confirmed=key is not None and pending is not None and t-pending.get(key,-1e9)<=.25
            if pending is not None and key is not None:pending[key]=t
            if gap_now<.10 or closest<.55 or confirmed:limit=.001;mode='imminent_close_body'
            else:limit=.35;mode='close_body_pending'
    ...
```

Main: create `close_pending={}` and call `risk_limit(...,plan_axis_arg,t,close_pending)`. After the call, prune it with `for k in [k for k,v in close_pending.items() if t-v>1.]:del close_pending[k]`.

Self-check (sim119 relative numbers, robot at origin, yaw -π+.152):
```python
y=-math.pi+.152;r=risk_limit((0,0,y),(.6*math.cos(y),.6*math.sin(y)),[(-.277,.747,-.364*math.cos(y),.10,1.)],None,119.,{})
assert r[1][0]['mode']!='imminent_close_body' or r[1][0]['closest_center_m']<.55
```

Skipped: innovation/jump gating and velocity covariance. Add them if logs show case 3 delaying a real stop. Validate on the 22b and moving runs before any lane .775 change. Lane is not the root cause here.