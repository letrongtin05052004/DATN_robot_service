**Verdict: APPROVE** as one controlled trial, behind instrument patch, with physical margins unchanged.

**Why:**
- Uncapped deadline is ~2+ s out at current closing speed. Deficit cost 37.9 is then cheap to defer, so MPPI parks and yaws late into the .056 m feasible band at the wall. That is the failure mode.
- 1.0 s cap is finite and non-postponable. Any sample reaches about .15 m lateral by 1 s (`.5*.6*1²/2`), leaving residual ≥.11, cost floor ≈`35*(.11/.25)^2=6.8`. The floor is shared by all samples, so ranking still favors max early lateral. Early-yaw samples gain ~27 over late-yaw samples, enough to beat PathFollow.
- `min(deadline, 1.0)` only ever makes the deadline earlier. A real encounter closer than 1 s is unchanged, and the safety stop stays intact.
- Arrival yaw is still governed by `passingHeadingPenalty` (blend starts at lateral .5), so the cap pushes yaw early, not at the lane.

```cpp
inline std::size_t deadlineIndex(double front,double ego,double body,double dt,std::size_t steps,double cap=1e9){
 if(steps<1||!(dt>0.))return 0;
 const double closing=std::max(.30,ego)+std::max(0.,-body);
 // ponytail: fixed early-yaw cap (trial 1.0s); drop or tune after OLS cost split.
 const double hi=std::max(.30,std::min(cap,static_cast<double>(steps)*dt));
 const double time=std::clamp((front-.67)/closing,.30,hi);
 const long k=std::lround(time/dt)-1;
 return static_cast<std::size_t>(std::clamp<long>(k,0,static_cast<long>(steps)-1));
}
// check: deadlineIndex(4.,.5,-.5,.1,30,1.)==9 && deadlineIndex(4.,.5,-.5,.1,30)==29
```

**Compare against baseline (same seed/scenario), sampled before front <2 m:**
- lateral to lane (target ≤.05 m residual)
- |yaw−axis| (target <.05 rad, because .15 rad gives .297 m extent, which is infeasible)
- vyaw peak and saturation count
- side flips (must be 0)
- NativeCostCritic max cost near the wall (must stay <180)

**Reject if:** yaw >.10 rad within 2 m, overshoot >.06 m, wall cost ≥180, or side flips. If rejected, revert to uncapped and let OLS decide.

Unchanged: lane .8, body .8, wall margins.