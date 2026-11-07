# Corrected brief: native mask diagnostic (no behavior change)

## Retractions from prior option B plan

1. **`FAILCTX` withdrawn.** The manager breaks on `fail_flag` after `CostCritic`, so the last Adam critic never runs on failed batches. Reordering critics does not change that. Option B cannot be refuted or confirmed by `FAILCTX`.
2. **"294 ≪ 1e6" withdrawn.** The native collision contribution is `1e6·(6/254)/48 = 492.126`. A finite heading cost of 294 can compete with that, so the claim that physical cost always wins is false.
3. **Mask threshold `delta ≥ collision_cost_` withdrawn.** It would classify nothing. The corrected threshold is derived below.

Option B stays parked. Invalid guidance at failure is only likely, not proven, and a heading hold while invalid can steer badly when the axis-parallel path is blocked.

## Formula (derived at runtime from live params, never hardcoded)

```
w_n = weight_/254                      // already normalized in protected weight_
C   = collision_cost · w_n / traj_len  // 492.1259843
F   = critical_cost · w_n              // 23.62204724  (per-point ≤ max(critical,255); sum/traj_len)
T   = (C + F) / 2                      // 257.874, midpoint, not C/2
d_b = post_b − pre_b                   // CostCritic delta only; ConstraintCritic sits inside pre
tol_b = 8·FLT_EPSILON·max(|pre_b|,|post_b|) + 1e-3
```

Classify each batch `b`:
- `free` if `−tol_b ≤ d_b ≤ F + tol_b`
- `coll` if `|d_b − C| ≤ tol_b`
- otherwise `amb`

The mask is valid only if all of these hold:
- `power == 1`
- `C − F > 4·max tol`
- every `d_b` and `post_b` is finite
- `n_amb == 0`
- batch count equals `costs.size()`

If any check fails, set `valid = false` and log the reason. Do not use float equality.

## Shared state (namespace-scope in the existing wrapper `.cpp`, forward-declared in the Adam `.cpp`)

```cpp
struct DiagMask {
  uint64_t seq; const void* data; const float* costs; size_t n; double now;
  bool valid, fail, consumed; std::vector<uint8_t> m;  // 0 free, 1 coll
  size_t nc, nf; float dfree_max, dcoll_min, dcoll_max;
  struct Prev { uint64_t seq; double now; bool valid; int side; float head, cruise; } prev;  // latched by Adam
};
DiagMask& diagMask();   // free fn, no header, no class
```

## Wrapper `score` sequence

1. Increment `seq`. Reset the mask to `valid=false, consumed=false`.
2. Copy `pre = data.costs`.
3. Call `CostCritic::score(data)` exactly once.
4. Classify the batches as above. Store `data` address, `costs.data()`, `n`, `now`, and `fail_flag`.
5. If `fail_flag` is set, warn unthrottled: `FAIL seq now n prev_seq prev_age valid side head cruise`.
   - The `prev` fields come only from the latch, which holds the last successful Adam invocation. That confirms prior invalidation without reading the same failed cycle.
   - Fallback retries share `now`, so they log the same `prev`. That is expected.

## Adam last-critic read

The mask is used only if all of these match: `seq` not consumed, same `data` address, same `costs.data()`, same `n`, and `valid`. Then mark it consumed. The manager calls Adam synchronously, only right after a successful native pass, so there is no async race.

Computed over post-custom costs (labeled **critic-stage, pre-control-noise, NOT final softmax**):
- `min_coll`, `min_free`, and `gap = min_coll − min_free`
- `rank_coll` = rank of best collided batch
- `competitive` = `nc > 0 && nf > 0 && gap < C`, meaning custom cost differences cancel the native increment

## Logging

- **1 Hz summary:** count of mixed cycles, count of competitive cycles, worst `gap`, best `rank_coll`, mask-invalid count, and `dfree_max` / `dcoll_min` / `dcoll_max` ranges (bounds come from data, not from the classifier's own threshold).
- **Transition log:** only when commit `valid` or `side` changes, including `now` and `seq`.
- No per-batch logging.

## Self-check (`test_diag_mask.cpp`, assert only)

- `C == 492.1259843` and `F == 23.62204724` within 1e-6, computed from params (1e6, 1000, 6, 48).
- Free and collision synthetic deltas classify correctly at `pre` values 0, 1e3, and 1e5.
- `d = T` gives `amb`, which makes the mask invalid.
- `power = 2` gives invalid.
- A NaN `post` gives invalid.
- `pre = 1e9` makes the `tol` guard fail, which gives invalid.
- Stale identity is rejected: wrong `seq`, a consumed mask, or a different `costs` pointer.

## Decision after one opposing run

- **Repeated `competitive` cycles with `nf > 0` near fails:** supports the single trial `collision_cost 1e6 → 1e9` (C becomes 492125.98). Change nothing else.
- **`min_free` beats `min_coll` by ≫ C every cycle:** cost-scale hypothesis rejected.
  - If `FAIL prev.valid=0` repeats, return to the guidance question with that evidence.
  - A heading hold needs its own exact gate, not this one.
- **Mask invalid often:** fix precision or params first, and draw no conclusion.

Collision handling, safety margins, planner, and weights stay untouched. Fresh scenarios are required before claiming a fix.

Skipped: per-batch bottom-k dump and exact final-softmax reconstruction. Add those only if the competitive count is ambiguous.