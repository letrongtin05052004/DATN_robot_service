# Ruling: native collision cost scale and next diagnostic step

## 1. Arithmetic check

Your number is correct. In this config, `weight_ = 6/254 = 0.0236220` and `traj_len = floor(48/1) = 48`.

| Case | Contribution to `data.costs(b)` |
|---|---|
| Colliding sample | `1e6 * 0.023622 / 48 = 492.126` |
| Non-colliding, upper bound | `max(critical_cost, 255) * 48 * w / 48 = critical_cost * w` = 7.09 at 300, 23.6 at 1000 |

Your "accumulation" worry does not apply. On collision the code assigns `traj_cost = collision_cost_` and then breaks. It does not add, so earlier point costs are discarded. A colliding sample's raw repulsive value is therefore exactly `collision_cost_`.

The separation holds whenever `collision_cost > critical_cost * traj_len`, which is true here (1e6 vs 48000).

Caveats:
- The formula assumes `cost_power == 1`. With power > 1 the contribution is `(raw * w / len)^p`.
- `traj_len` changes with `trajectory_point_step`. Step 2 gives 24 points, which doubles the per-sample number.

Corollary: the existing `native_pre < 1e6` screen means nothing. `native_pre` is also the sum of every critic that ran before the custom one, not CostCritic alone. Retire that screen or relabel it in the log. Do not reinterpret it.

## 2. Hypothesis: mixed control, then whole-batch fail next cycle

The hypothesis is justified as plausible. It is not proven. Known facts:

- MPPI outputs a softmax-weighted average of sampled controls, with weights `exp(-(c - c_min) / T)`. That average is not any scored sample. Its rollout is never collision-checked in the cycle that produces it. Averaging around a non-convex obstacle can produce a colliding mean even when every heavily weighted sample is free.
- Softmax is shift-invariant. Only cost differences between samples matter. A 492 penalty is decisive only if the custom terms' spread among competitive samples is well below 492. With heading around 441, deficit around 935, and gap up to 2e5, colliding samples can hold real weight mass.
- Warm start shifts the averaged sequence forward. If that sequence sits near the obstacle, the next cycle's noise cloud can collide entirely, which sets `fail_flag`.

What the logs cannot show:
- `fail_flag` only means "all samples collided." It says nothing about a mixed previous batch.
- The chosen sample `best` in the custom critic is the argmin over costs that exist when the custom critic runs. It is neither the executed control nor the final argmin if later critics run.

No causal claim is allowed until the weight mass on colliding samples is measured.

## 3. Trial: `collision_cost` 1e6 to 1e9

- **Scale:** gives `492126` per colliding sample. This is a unit correction, not a sweep: it restores the original intent that collision dominates.
- **Precondition:** derive the value from logged data, not by guessing. Require `collision_cost * w / len > k * (max custom total spread among low-cost samples)`, with `k` around 2 to 3. If the logged custom spread exceeds about 2e5, 1e9 is marginal (492k vs 2e5 is only 2.5x). Then pick one value from the same formula, once. Do not iterate.
- **Float headroom:** `data.costs` is float. The step size near 5e5 is about 0.03, harmless. Comparisons stay sane.
- **All-collide case:** the change is a no-op. Every sample gets the same +492k, softmax is unchanged, and `fail_flag` behaves the same. It neither helps nor harms.
- **Stop criteria:**
  - `fail_flag` rate rises versus the wrapper baseline.
  - Logged minimum gap or held gap worsens.
  - Stop-and-stall rate rises. Stronger avoidance can make the planner prefer freezing, so watch for that.
- **Not a guidance replacement:** keep the geometry, caps, thresholds and algorithm frozen. Change only this one parameter.
- **Gate:** run the trial only after the mask diagnostic shows colliding samples among the low-total-cost set (bottom-k) or holding non-trivial softmax mass.

## 4. Smallest mask exposure, no native fork

Use your before/after delta idea inside the existing wrapper. It is the minimal approach and is exact for this config.

- **Capture:** copy `data.costs` before delegating to native `score()`, then compute `delta = after - before`.
- **Classify:** `collide[b] = delta[b] >= 0.5f * collision_cost * weight / traj_len`. Use a half threshold, never float equality.
  - Read `weight` and `collision_cost` from params. Divide weight by 254 yourself.
  - Compute `traj_len` the same way as native: `floor(steps / step)`.
  - Assert `cost_power == 1`. Otherwise mark the mask invalid.
- **Log, throttled:** `n_collide`, `n_free`, minimum delta among free samples, and minimum delta among colliding samples. The last two prove the separation holds at runtime.
- **Defer for now:** sharing the mask with the custom critic to get collide-in-bottom-k and softmax weight mass. That needs a channel between the two plugins:
  - A shared inline static only works if both plugins live in the same `.so`.
  - Otherwise duplicated statics silently break it.
  - This is the next increment, not part of the current wrapper task.

Skipped: per-sample softmax mass and bottom-k cross-check. Add them once `n_collide > 0` appears together with `fail_flag = 0`. That mixed-batch evidence is the trigger for both the channel and the 1e9 trial.