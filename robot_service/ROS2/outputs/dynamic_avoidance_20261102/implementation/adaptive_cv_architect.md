**Verdict:** adaptive CV Kalman is defensible. Weighted or exponential LS is not. It is still a fixed effective window, so it has the same lag/noise tradeoff you already measured. Same-sign sustained innovation beats NIS here. Leg alternation flips sign every frame, so two consecutive same-sign innovations above `.08` need about 4σ of opposing noise. A real crossing or stop produces exactly that pattern within 0.2–0.3 s.

**Not run here.** No gate numbers are claimed. The code and the multi-seed gate script are below. Run them before you trust the tuning.

### Patch to `Tracker.update`

Replace the block from `track['x'],track['y']=x,y` through the end of the OLS `if` block.

```python
# top of file
import numpy as np,cv2

def _kf(x,y,vx,vy):
    k=cv2.KalmanFilter(4,2,0,cv2.CV_64F)
    k.measurementMatrix=np.eye(2,4);k.measurementNoiseCov=np.diag([.0004,.0034])
    k.statePost=np.array([[x],[y],[vx],[vy]]);k.errorCovPost=np.diag([.01,.01,.25,.25])
    return k

def _kf_step(track,dt,x,y):
    # ponytail: white-accel CV, base q=.003; maneuver = 2 same-sign |nu|>.08
    # per axis reopens that axis' vel cov (.25). Upgrade: IMM if turns fail.
    k=track['kf'];F=np.eye(4);F[0,2]=F[1,3]=dt;k.transitionMatrix=F
    a,b,c=.003*dt**3/3,.003*dt**2/2,.003*dt
    k.processNoiseCov=np.array([[a,0,b,0],[0,a,0,b],[b,0,c,0],[0,b,0,c]])
    p=k.predict();nu=(x-p[0,0],y-p[1,0]);P=k.errorCovPre.copy();last=track['nu']
    for i in 0,1:
        if abs(nu[i])>.08 and nu[i]*last[i]>0:
            P[2+i,2+i]+=.25;P[i,i]+=.01;track['boosts']=track.get('boosts',0)+1
    k.errorCovPre=P;s=k.correct(np.array([[x],[y]]));track['nu']=nu
    track['x'],track['y'],track['vx'],track['vy']=(float(v) for v in s[:,0])
```

```python
            # in update(), replacing the OLS block:
            track['x'],track['y']=x,y
            dt=t-track['points'][-2][0] if len(track['points'])>1 else 0.
            if track.get('kf') is not None and dt>0:_kf_step(track,dt,x,y)
            else:
                history=[p for p in track['points'] if t-p[0]<=1.5]
                if len(history)>=4 and history[-1][0]-history[0][0]>=.3:
                    mt=sum(p[0]-t for p in history)/len(history)
                    mx=sum(p[1] for p in history)/len(history);my=sum(p[2] for p in history)/len(history)
                    den=sum((p[0]-t-mt)**2 for p in history)
                    if den>1e-8:
                        vx=sum((p[0]-t-mt)*(p[1]-mx) for p in history)/den
                        vy=sum((p[0]-t-mt)*(p[2]-my) for p in history)/den
                        track['x'],track['y'],track['vx'],track['vy']=mx-vx*mt,my-vy*mt,vx,vy
                        track['kf']=_kf(track['x'],track['y'],vx,vy);track['nu']=(0.,0.)
```

In the surface-only retention branch, add `track['kf']=None` after the `vx*=.5` line. The KF reinitialises from OLS on the next real cluster.

### Edge handling

- **Variable DT:** `F` and `Q` are rebuilt from the real `dt` on every step.
- **Rewind:** the existing `t<=last_time` reset wipes tracks, which also clears each `kf`.
- **Outlier:** the existing `.40` association gate rejects gross outliers before `correct`. One isolated spike cannot boost, because a boost needs two consecutive same-sign hits.
- **Gap up to 0.4 s:** handled by `dt` in `F`/`Q`. Prediction covariance grows naturally.
- **Lateral deadzone:** none. A true crossing triggers the boost through innovations.

### Gate script: `gate_kf.py`

```python
import random,statistics
from dynamic_speed_guard import Tracker
def run(truth,sec,seed):
    rng=random.Random(seed);tr=Tracker();out=[]
    for k in range(int(sec/.1)):
        t=k*.1;x,y=truth(t);leg=.05 if k%2 else -.05
        r=tr.update(t,[(x+rng.gauss(0,.02),y+leg+rng.gauss(0,.03))])
        if r:out.append((t,)+r[0][:4])
    return out,sum(q.get('boosts',0) for q in tr.tracks)
fails={'straight':0,'cross':0,'stop':0};false_boost=[]
for seed in range(50):
    o,b=run(lambda t:(.6*t,0.),5.5,seed);o=[p for p in o if p[0]>=1.5];false_boost.append(b)
    f=max(abs(p[2]+p[4]*2.4) for p in o);fails['straight']+=not(max(abs(p[2]) for p in o)<.05 and max(abs(p[4]) for p in o)<.06 and f<.10)
    o,_=run(lambda t:(0.,max(0.,t-1.)*.5),4.,seed)
    fails['cross']+=not(any(p[0]<2. and p[4]>.3 for p in o) and all(abs(p[2]-max(0.,p[0]-1.)*.5)<.15 for p in o if p[0]>2.))
    o,_=run(lambda t:(0.,.5*min(t,2.)),5.,seed)
    fails['stop']+=not(max(p[2] for p in o)-1.<.10 and abs(o[-1][4])<.05)
print('seed0 must pass; fail counts /50:',fails)
print('false maneuver boosts/5.5s straight: mean',statistics.mean(false_boost),'max',max(false_boost))
```

Run it with `python3 -m unittest` followed by `python3 gate_kf.py`.

### Acceptance

- **Seed 0:** all three gates pass with thresholds unchanged.
- **Other seeds:** each gate fails on fewer than 5 of 50 seeds.
- **False boosts:** mean below 0.2 per straight walk.

### If acceptance fails

Change one knob at a time:

1. **Straight walk boosts falsely:** raise the threshold `.08` to `.10`.
2. **Crossing too late:** lower the threshold to `.07`.
3. **Stop overshoot:** raise the boost `.25` to `.5`.
4. **Forecast noisy:** lower base `q` to `.002`.

If no setting passes all three, CV is the wrong model for stops. Escalate to a 2-model IMM, still on `cv2`.

Skipped: IMM and NIS chi² gating. Add them when the multi-seed false-boost or fail rate stays above the thresholds after this tuning.