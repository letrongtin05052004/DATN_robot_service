## Short answer
Yes, `.75` is justified by geometry rather than tuning. It is the lane that equalizes person clearance and wall clearance at any yaw. More heading gain is the wrong lever: weight 12 already crawled more than weight 5.

## Math
Variables: lane `L` (person center to robot center), corridor `W = 1.20` (person center to wall), person radius `r = .30`, robot lateral extent `e(ψ) = .26cosψ + .27sinψ`.

- person gap = `L - r - e`
- wall gap = `W - L - e`
- Equal gaps give `L = (W + r)/2 = (1.20 + .30)/2 = .75`. The `e` term cancels, so this holds for any yaw.

At ψ = .178, `e = .3036`:

| lane | person gap | wall gap | min |
|---|---|---|---|
| .80 | .196 | **.096** (< critical .10) | .096 |
| .75 | .146 | .146 | **.146** |
| .70 | **.096** (< .10) | .196 | .096 |

`.75` maximizes the minimum gap. `.80` and `.70` both breach the .10 critical clearance once yawed by .178.

Heading alternative: driving ψ to 0 gives `e = .26`, so `.80` would leave wall gap .14. But that needs the yaw to converge before the encounter. Runtime shows heading 12 gave 15 crawls versus 5 at weight 5. The added steering cost competes with cruise, so the robot slows instead. Geometry fixes the cause, and heading gain only fights the symptom.

## Why preferred `.5` pushes toward the wall
The person-gap penalty `((pref - g)/pref)^2` has nonzero gradient everywhere below `pref`. Lane `.80` adds a deficit pull outward on top of that. Native inflation only pushes back hard near the inscribed radius. So the equilibrium sits where both gradients match, near the wall.

Gap cost at the `.75` lane (person gap .146, weight 20):
- pref `.70`: `(.554/.70)^2 = .626`, so 12.5 max term plus `.25·mean`
- pref `.5`: `(.354/.5)^2 = .50`, so about 10

Native wall cost is a few tens near the wall. At `.75` the two terms are the same order of magnitude, which explains why `.75` balances where `.80` does not.

## Static-mask native cost
No. Masking inflation hides the real wall from CostCritic and weakens collision protection. Keep it.

## Validator issues (no code change needed for the YAML change)
1. The `side_blocked` lateral probe is `±.28`, below the yawed extent `.3036`, and it treats only cost `≥254` as blocked. That is why `.80` validated even though it leaves only .096 to the wall. This is acceptable, because native cost still guards the wall. Just note that the validator is permissive.
2. The `passingLane` floor of `.70` assumes `.27 + .30 + .10 = .67`. Yawed, the requirement is `.3036 + .30 + .10 = .7036`, so the `.70` fallback breaches critical clearance at ψ ≥ ~.17. Optional minimal fix (one token):
```cpp
for(double distance=preferred;distance>=.75-1e-6;distance-=.05){
```
This makes the loop try `.75`, then the other side, then no preference. The gap cost and CostCritic still decide the outcome.

## Recommendation
```yaml
passing_clearance: 0.75   # = (W + r)/2, equal person/wall gap at any yaw
passing_heading_weight: 5.0   # revert; 12 measured worse (15 vs 5 crawls)
```
Keep everything else unchanged: pure pursuit, radius .30, critical .10, preferred, cruise 200/.40, and all watchdogs.

## Retest
Run the same wall case 20 times. Log per run: `min gap`, `crawl count`, `stopped`, `deadlock`, `lane` chosen, `native/gap/def/head/cruise` terms.

Pass criteria:
- min gap > .10 on all runs
- crawls ≤ 5 (old baseline)
- 0 deadlocks
- proactive PASS
- goal success

If crawls persist at `.75`, look at whether the native term near the wall still beats cruise, and lower heading weight before touching the lane. No guarantees: noise jumps of ~.01–.02 in x/y eat roughly 10% of the .146 margin.