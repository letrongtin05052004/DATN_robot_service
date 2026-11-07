**Verdict: approve the minimal proposal (1.0 s, k=4) with conditions.** No model replacement.

**Why continuous shrink beats a fixed deadzone**
- The factor `v²/(v²+4σ_v²)` equals `t²/(t²+4)`, a Wiener/James-Stein style shrink driven by the slope's own t-statistic. At t=2 it halves the slope, at t=4 it keeps 0.8, and at t≥6 it keeps more than 0.9.
- A deadzone fails both ways:
  - It cuts a real 0.12-0.2 m/s walker at a fixed point regardless of how much evidence supports the motion.
  - It passes noise just above the cutoff.
  - The step at the threshold creates limit chatter at the `.12` gate in `risk_limit` and the `.15` gate in the forecast.
- The shrink adapts to each track's noise (leg-split facets, far range) without a tuned constant.

**Risks to verify**
1. **Speed bias near the gates.** Assume about 10 Hz, 1.0 s window, n≈10, den≈0.83 and σ_pos≈0.03:
   - σ_v≈0.033.
   - A true 0.1 m/s walker has t≈3, so it reports about 0.07 m/s. That is already below the `.12` gate, so behaviour does not change.
   - A true 0.2 m/s walker has t≈6, so it reports about 0.18 m/s. It passes, with a small margin.
   - The 0.12-0.17 m/s band is where real motion gets suppressed. Measure it.
2. **Axis anisotropy.** Shrinking x and y separately is not rotation-invariant. A 45° walker has both components shrunk harder than an axis-aligned walker at the same speed, which biases heading toward the axes. If the heading test fails, use one factor:
   ```python
   g=(vx*vx+vy*vy)/(vx*vx+vy*vy+4.0*(evx+evy)+1e-12);vx*=g;vy*=g
   ```
   Same cost, invariant.
3. **Onset and reversal lag.** A constant-velocity misfit inflates the residual, which inflates σ_v, which shrinks the slope exactly when acceleration matters. The EMA compounds this. Onset passed (first crossing at 1.7 s). Reversal is untested.
4. **Small n.** At n=4 there are only 2 degrees of freedom, so the variance estimate is heavy-tailed. One outlier can collapse or skip the shrink.
5. **Gait.** Leg alternation along the walk direction inflates `evx` for real walkers.

**Required extra tests** (sim harness, at least 200 seeds, same noise model)

| Case | Gate |
|---|---|
| Constant speed 0.10 / 0.15 / 0.20 / 0.30 m/s × heading 0 / 45 / 90° | 0.2 m/s: reported speed >0.15 within 1.2 s, ≥95% seeds. 0.10: no false `imminent_*`. Heading error <15° at 0.3 m/s |
| Static body, noise only | Zero tracks >0.12 m/s for >0.2 s |
| Onset 0 to 0.6 m/s crossing | Unchanged: crossing first <2.0 s |
| Reversal 0.4 to -0.4 m/s along robot axis | Sign flip of reported v within 0.8 s; `imminent_close_body` not lost while approaching |
| Decelerate to stop | Stop overshoot <0.10 m |
| Gait: ±0.05 m 2 Hz lateral alternation at 0.5 m/s | Forecast error <0.10 m |
| 1-2 frame dropouts (n=4 path) | No forecast jump >0.15 m |
| Outlier: one 0.2 m spike in window | Speed spike <0.12 m/s |

Add one assert self-check next to the tracker:
```python
def _check_shrink():
    import random;random.seed(0);tr=Tracker()
    for k in range(30):t=k*.1;tr.update(t,[(.2*t+random.gauss(0,.03),random.gauss(0,.03))])
    vx,vy=tr.tracks[0]['vx'],tr.tracks[0]['vy']
    assert .14<vx<.24 and abs(vy)<.08,(vx,vy)
```

**Code nits**
- The `ponytail:` comment is stale ("1.5s halves slope variance"). Rewrite it: `ponytail: 1.0s OLS + t²/(t²+4) slope shrink; upgrade to CV Kalman only if reversal/slow-walker gates fail.`
- Name the `4.0` constant once (`SHRINK_K`), since tests sweep it.
- Keep 1.0 s. The 1.2 s window's stop failure and later crossing (1.8-1.9 s) outweigh one fewer straight-walk failure.

**Safety statement**
- The shrink biases speed only downward, which is the unsafe direction for the advisory limiter.
- This is acceptable because the raw collision monitor and footprint are unchanged and independent.
- The slow-walker test above is the release gate.