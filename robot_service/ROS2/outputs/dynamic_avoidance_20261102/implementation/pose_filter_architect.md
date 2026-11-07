**Plan: revert round13, then smooth what the tracker publishes**

**0. Revert round13 endpoint/stage change**
Restore the round12 critic and parameters exactly: no fullstops, min .089. Leave critic weights untouched this round. The fix belongs in perception.

**1. Tracker diff (only change)**

```python
            history=[p for p in track['points'] if t-p[0]<=1.5]
            # ponytail: same CV least-squares fit; publish its intercept at t
            # instead of raw last centre (single-leg jumps ~.1). Window 1.5s
            # halves slope variance vs 1.0s. Upgrade: CV Kalman if lag fails gate.
            track['x'],track['y']=x,y
            if len(history)>=4 and history[-1][0]-history[0][0]>=.3:
                mt=sum(p[0]-t for p in history)/len(history)
                mx=sum(p[1] for p in history)/len(history);my=sum(p[2] for p in history)/len(history)
                den=sum((p[0]-t-mt)**2 for p in history)
                if den>1e-8:
                    vx=sum((p[0]-t-mt)*(p[1]-mx) for p in history)/den
                    vy=sum((p[0]-t-mt)*(p[2]-my) for p in history)/den
                    track['x'],track['y']=mx-vx*mt,my-vy*mt   # raw slope: unbiased intercept
                    track['vx']=.5*track['vx']+.5*vx;track['vy']=.5*track['vy']+.5*vy
```

Rules for the rest of the code:
- **Raw points** (`points[-1]`) stay in place for association, the residual sort, and the retention ring/surface match. Those are evidence.
- **Fitted position** is used for everything published. Replace `_,x,y=track['points'][-1]` with `x,y=track['x'],track['y']` in four places:
  - stopped cloud cell
  - `body_cloud`
  - tracks message
  - `return` (feeds `risk_limit`)
- In the retention branch, keep appending the raw point as today. Do not refit it, so `track['x/y']` keeps its last fitted value.
- **Deque length:** `deque(maxlen=25)` holds 1.5s only at ≥17Hz or below. Confirm `/scan` is 10Hz. If it is 20Hz, use `maxlen=40`.

**2. Why this beats a deadband (estimate; the gate test must confirm)**

Least-squares with N uniform samples over window W:
- **Slope std** ≈ σ·√(12/N)/W:
  - 1.0s, N=10: ≈1.10σ
  - 1.5s, N=15: ≈0.60σ
- **Endpoint position std** ≈ σ·√(4/N): 0.63σ falls to 0.52σ. Raw last centre is 1σ.

The fake drift term vy·2.4s therefore drops by about 45%, then further through the existing EMA. A true crossing is not zeroed, which a deadband would do. Lag:
- **Ramp onset:** bounded by the window, and a constant-velocity fit is unbiased once the window is full.
- **Stop:** the intercept overshoots briefly. Raw LiDAR and CollisionMonitor are untouched.

**3. Gate test** (`test_tracker_smoothing.py`, plain asserts, Gazebo-free)

```python
import random,math
from adam_dynamic_speed_guard import Tracker   # adjust import to module name
random.seed(0);dt=.1

def run(truth,T):
    tr=Tracker();out=[]
    for k in range(int(T/dt)):
        t=1+k*dt;x,y=truth(t-1)
        leg=.05 if k%2 else -.05            # alternating single trouser leg
        o=tr.update(t,[(x+random.gauss(0,.02),y+leg+random.gauss(0,.03))])
        if o:out.append((t-1,)+o[0][:4])
    return out

# straight gait: lateral y const; fitted y and vy must reject leg jitter
s=run(lambda t:(.6*t,0.),4.)[15:]
assert max(abs(p[2]) for p in s)<.05, 'lateral pos noise'
assert max(abs(p[4]) for p in s)<.06, 'fake lateral vy'
assert max(abs(p[2]+p[4]*2.4) for p in s)<.10, '2.4s forecast stays outside critical'

# real crossing starts at t=1s, vy=.5: must be detected with bounded lag
c=run(lambda t:(0.,max(0.,t-1)*.5),4.)
assert any(p[0]<2.0 and p[4]>.3 for p in c), 'crossing vy lag >1.0s'
assert all(abs(p[2]-max(0.,p[0]-1)*.5)<.15 for p in c if p[0]>2.0), 'crossing pos lag'

# walk then stop at t=2s: overshoot bounded, vy decays
st=run(lambda t:(0.,.5*min(t,2.)),5.)
assert max(p[2] for p in st)-1.0<.10, 'stop overshoot'
assert abs(st[-1][4])<.05, 'stop vy residual'
print('ok')
```

**4. Order**
1. Make sure round12 reproduces (no fullstop, min ≈.089).
2. Apply the tracker diff and pass the test.
3. Run Gazebo. Accept if: no fullstop, minnear ≥.089, proactive gap ≥ round12, telemetry PASS, and logged body y jitter at the stop scene is under .05.

Skipped: velocity deadband (it hides true crossings), Kalman/IMM, and critic tuning. Add a Kalman only if the crossing-lag gate fails at 1.5s. Then try 1.2s before adding any model.