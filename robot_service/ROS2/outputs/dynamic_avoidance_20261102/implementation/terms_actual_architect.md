**Read of the log**

| phase | dk | native | gap | over | dominant |
|---|---|---|---|---|---|
| far (47) | 47 | 16–33 | 0 | ~0 | native |
| approach | 34–20 | ~12.7 | 1.8–5.4 | 9.89 spike | native + gap |
| near | 5 | 12.6–38 | 7–9 | ~0 | native, then gap |
| abreast | 5 | 103.57 | 2.46 | 73.72 | native ≈ over |

- Early 1 s cap targets `over` (lateral jump). Best case it removes the 73.72 and the 9.89 spike.
- Abreast total without `over` is still about 106, and native is about 97% of that. So **native in the critical band is the remaining blocker after the cap.** The cap cannot fix this; it is the corridor geometry.
- Corridor is 10.195–10.255, 0.06 wide. Any yaw >0.1 puts a footprint corner outside it. Native will sit in the critical band whenever abreast. Expect 40–100+ even with a perfect cap.
- Native at 16–33 while far (gap 0, def ≤0.13) is suspicious. Inflation from the person should not reach that far. Likely PathFollow/PathAlign fighting the 0.8↔0.75 retarget, or wall inflation. This needs decomposition, not guessing.

**Lane revalidation 0.8→0.75**

- Yes, gate it, but not now. Hold until the early-cap run, as planned.
- Correct rule for later: decrease only on a persistent lethal or footprint-collision hit at 0.8. Use N consecutive cycles or the probe stable over about 1 s. Never decrease on inflated cost alone.
- The log shows 0.80→0.75→0.80→0.75 at dk=5. Each flip resets the target and inflates native/PathFollow. In the early-cap run, count flips per approach. If flips are above 1, hysteresis is the next fix.
- 0.75 is physically valid: 0.19 margin over a nominal 0.3 person. The 0.4 body is a deliberate cushion. Keep 0.8 as the ceiling.

**Diagnostics: yes, split native**

1. Check first for zero code: newer Nav2 MPPI has `publish_critics_stats: true`, which publishes per-critic cost on `~/critics_stats`. If your version has it, use it and stop there.
2. Otherwise, add to your own log only, without touching the installed critics:
   - Costmap cost along the best trajectory, max and mean (footprint or center, matching `consider_footprint`).
   - Physical min gap from the footprint to the wall and to the person body.
   - Count of best-trajectory poses with cost ≥ `near_collision_cost` or the critical threshold.

   This lets you estimate CostCritic ≈ weight × band-pose cost. PathFollow is roughly native minus that. This is enough to decide.

**`critical_cost` 1000→300**

- That is the Nav2 default. It lowers the penalty for poses in the critical band, so native abreast drops a lot.
- Risk: with a 0.06 window, the optimizer will trade into the band on the wall side. Center can then dip below 10.195 and the static gap check fails. Yes, it can reintroduce the static gap fail. It is most likely while yaw is nonzero.
- Only try it if decomposition shows CostCritic is more than about 70% of native abreast. Gate the test on the logged physical wall gap staying ≥ 0.11.

**Separate static/dynamic inflation**

- Not possible natively without a custom layer or a second costmap. Agree: skip it.

Skipped: hysteresis code and a `critical_cost` change. Add hysteresis when flips >1 after the cap. Change `critical_cost` when CostCritic dominance is confirmed.