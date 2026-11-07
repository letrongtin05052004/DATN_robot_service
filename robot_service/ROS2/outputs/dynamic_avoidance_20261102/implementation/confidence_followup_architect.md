**Diagnosis: fix measurement first, estimator second.**

Gait noise is not white. Single-leg fallback (`groups.append(a)` for an unpaired leg) moves the "centre" about ±0.06–0.10 m laterally each time the visible leg changes, at step frequency (~1–2 Hz). That gives only about 2–3 independent samples per second. So OLS SE, pair averaging, median3 and KF all see far less information than the 10 Hz sample count suggests. No linear CV filter can turn this into a reliable 0.1 m/s lateral estimate in 2 s.

**Identifiability, rough numbers (not a guarantee):**
- OLS slope SE = σ/√Σ(tᵢ−t̄)². For a 1.5 s window, Σ ≈ T²·N_eff/12.
- With N_eff ≈ 4 (correlated legs) and σ ≈ 0.07: SE ≈ 0.07/√(2.25·4/12) ≈ 0.08 m/s.
- So 0.24 false forecast ≈ 3 SE from noise, plus the 0.5 EMA keeping it alive.
- A true 0.1 m/s lateral move is ~1.2 SE. Not separable from gait sway in under 2 s on single-leg data. That is physics of the observation, not tuning.
- Paired midpoints cancel leg alternation: σ drops to about 0.02–0.03 and N_eff approaches the frame count. Then SE ≈ 0.02 m/s, and both 0.2-in-1.2 s and false <0.10 are reachable.

**Route, minimal and principled:**
1. `clusters` tags each observation with a weight: pair or body = 1, lone leg = 0.15. Lone legs still give position, but have little influence on slope.
2. Weighted LS replaces OLS. Same CV model and intercept.
3. Replace the k-shrink and 0.5 EMA with a significance gate: publish v only if |v| > 2·SE (SE from fit residuals), otherwise 0. The gate is unbiased once passed, so settled 0.1 lateral is full value (this fixes min_settled 0.30). Stop collapses to 0 as soon as the slope loses significance, which bounds overshoot.

No ridge prior on previous velocity. That prior reintroduces EMA lag, which is the stop-overshoot failure.

Diff:

```python
# clusters(): tag weight
        if matches:
            _,j,b=min(matches);used.add(j);groups.append(((a[0]+b[0])/2,(a[1]+b[1])/2,1.))
        else:groups.append((a[0],a[1],.15))
# and body groups: groups.append((*accepted,1.))
```

The candidates filter in `process_scan` must keep the tuple: `near_structure(p)` reads only p[0], p[1], so it already does.

```python
# Tracker.update: replace the `for x,y in centers:` header and the fit block
        for c in centers:
            x,y=c[0],c[1];w=c[2] if len(c)>2 else 1.
            ...
            track['points'].append((t,x,y,w));track['last']=t;track['last_center']=t
            track['x'],track['y']=x,y
            # ponytail: weighted CV LS + 2-sigma significance gate. Lone legs
            # carry gait alternation (correlated, ~N_eff 2-3/s) so weight .15.
            # Ceiling: pure single-leg tracks stay near zero velocity; upgrade
            # is gait-phase leg association, not a new filter.
            h=[p for p in track['points'] if t-p[0]<=1.5]
            if len(h)>=4 and h[-1][0]-h[0][0]>=.3:
                W=sum(p[3] for p in h);mt=sum(p[3]*(p[0]-t) for p in h)/W
                mx=sum(p[3]*p[1] for p in h)/W;my=sum(p[3]*p[2] for p in h)/W
                den=sum(p[3]*(p[0]-t-mt)**2 for p in h)
                if den>1e-8:
                    vx=sum(p[3]*(p[0]-t-mt)*(p[1]-mx) for p in h)/den
                    vy=sum(p[3]*(p[0]-t-mt)*(p[2]-my) for p in h)/den
                    r=sum(p[3]*((p[1]-mx-vx*(p[0]-t-mt))**2+(p[2]-my-vy*(p[0]-t-mt))**2) for p in h)
                    se=math.sqrt(r/max(1e-6,W-2*W/len(h))/den/2)
                    track['x'],track['y']=mx-vx*mt,my-vy*mt
                    track['vx'],track['vy']=(vx,vy) if math.hypot(vx,vy)>2*se else (0.,0.)
```

The retention path appends `(t,x,y)`. Change it to `(t,x,y,0.)` so a held point never biases the slope. `[1:]` and `[-1][1]` indexing still works.

Self-check (synthetic 10 Hz data, not run here). Run it, then the 50-seed probe:

```python
# test_tracker_gate.py
import random,math
from guard import Tracker
def run(vy,legs,T,seed=0,stop=None):
    random.seed(seed);k=Tracker();y=0.;out=[]
    for i in range(int(T*10)):
        t=i/10;v=0. if stop and t>=stop else vy;y+=v*.1
        if legs and i%5<2:c=(1+random.gauss(0,.02),y+(.08 if i%10<5 else -.08)+random.gauss(0,.02),.15)
        else:c=(1+random.gauss(0,.02),y+random.gauss(0,.02),1.)
        tr=k.update(t,[c]);out.append((t,tr[0][3] if tr else 0.))
    return out
for s in range(50):
    assert max(abs(v) for _,v in run(0.,True,2.4,s))<.10,s
    assert any(v>=.15 for t,v in run(.2,True,1.21,s) if t<=1.2),s
    assert max(abs(v) for t,v in run(.5,False,4,s,stop=2.) if t>2.5)<.10,s
print('ok')
```

Skipped: hysteresis on the gate (add if limits chatter at the threshold) and gait-phase leg pairing (add only if lone-leg-only tracks must report slow motion). On the classifier question: yes, the root cause is centre observations that are not true person centres. Lone-leg down-weighting is the minimal classifier-side fix. Do not shrink the physical margin.