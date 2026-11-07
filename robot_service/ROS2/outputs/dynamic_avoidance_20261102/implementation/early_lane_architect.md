**Decision: instrument first. One run, one log line.** Not endless guessing: two facts in logs/code may make deadline change a no-op.

**1. No `ADAM passing commit:` line anywhere in posted logs.**
If no commit, `preferred_valid=false`, `deadline` stays `steps-1`, and side/deficit/heading cost is zero. Fixed 1.0s deadline would change nothing. Check full log first:
```
grep -c "ADAM passing commit" controller_server.log
```
If 0, failure is in commit gating (`passingAxisAligned`, `passingCorridor`, `passingLane`), not deadline timing.

**2. Gap critic and lane critic likely contradict.** This assumes `predictedGap` subtracts robot 0.4 radius. Logs fit that: center distance √(.75²+.65²)=.99, minus .3, minus .4, gives gap .29.
- Lane target: 0.80 lateral at abreast, so gap = .80 − .30 − .40 = **0.10 = `critical_clearance`**.
- Gap critic wants ≥ .70 gap, so 1.40 lateral.
- Lane exactly where the lane critic aims is near-max gap penalty (×20, plus `maximum` term). The cheapest way to avoid that is never coming abreast: slow down. That matches min speed .001 and the 527 spike at gap .29.

This alone explains the postponement without any deadline story. Verify before tuning.

**Deadline math, for later:**
- 1s reachable lateral at .5 m/s, .6 rad/s ≈ v·ω·t²/2 = .15.
- Need about .29.
- At 1s, early yaw gives deficit .14, cost 35·.14² = .69. Late yaw gives .29, cost 2.94. Δ ≈ 2.25.
- At horizon 2.4s, both trajectories can reach .8, so Δ ≈ 0.

So a fixed early checkpoint gives finite, physically grounded pressure. It is defensible as `dk=min(dk, round(1.0/dt))`. It is not a guarantee. It is useless if issue 1 or 2 holds.

**Instrument patch** (throttled, best trajectory only, no behavior change). Accumulate per-batch components, then log for `best`:
```cpp
// before batch loop
std::vector<float> c_gap(batches),c_def(batches),c_head(batches),c_over(batches);
// inside batch loop, after deficit / h / overshoot computed (sum over tracks):
c_def[b]+=side_weight_*deficit*deficit;
c_head[b]+=heading_weight_*h/std::max<size_t>(hn,1);
c_over[b]+=side_weight_*overshoot*overshoot;
// before data.costs(b)+=
c_gap[b]=weight_*(maximum+.25*sum/std::max<size_t>(count,1));
// after best found
RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,
 "ADAM terms: valid=%d dk=%zu gap=%.2f def=%.2f head=%.2f over=%.2f total=%.2f",
 tracks.empty()?0:(int)preferred_valid[0],deadline.empty()?0:deadline[0],
 c_gap[best],c_def[best],c_head[best],c_over[best],data.costs(best));
```
Also enable Nav2 `publish_critics_stats: true` (Jazzy+, if available) to see CostCritic's share near 1801000.

**Next steps by outcome** (one change per trial):
1. If `valid=0` throughout, fix commit gating. Deadline is irrelevant.
2. If `valid=1` and `gap` ≫ `def` near abreast, it is the contradiction. Set `preferred_clearance: 0.10` (equal to lane gap). Do not raise `passing_clearance` without measured corridor width. 0.80 lateral already needs ~1.2m free on the pass side.
3. If both look sane and `def` is small at horizon, trial `dk=std::min(dk,(size_t)std::lround(1.0/data.model_dt))`. Leave the rest unchanged.

Safety guarantee is unchanged under all three: CostCritic and collision checking are untouched. Steady .3–.6 m/s is not guaranteed by any of these. It is only plausible once critics stop fighting.

skipped: CSV dump of all batches. Add when the best-trajectory log shows terms that don't sum to the jump.