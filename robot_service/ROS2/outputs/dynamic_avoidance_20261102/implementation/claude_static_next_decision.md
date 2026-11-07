**Pick A.** Only option that answers "why fast lost" with zero behavior change. B changes sampling distribution, so it confounds the 89..94 stall. C is a fix, premature until the losing cost term is known.

Evidence so far: 84 fast had lowest post-cost but lost. 85 slow won on pre-constraint delta. Selection-stage ranking is the suspect, not sampling. Tap at final argmin, same call, same mask. No join across batches.

```python
# in Adam idle, right before final argmin. diag off by default.
# ponytail: per-call list on existing ctx, no plugin layer; upgrade to logger if kept >1 week
def _diag_rank(ctx, step, costs, terms, tail_speed, collfree, chosen):
    if not getattr(ctx, "diag_rank", False):
        return
    n = len(costs)
    assert all(len(v) == n for v in terms.values()) and len(tail_speed) == n and len(collfree) == n, "mask mismatch"
    order = sorted(range(n), key=lambda i: costs[i])
    fast = [i for i in range(n) if collfree[i] and tail_speed[i] >= 0.3]
    best_fast = min(fast, key=lambda i: costs[i]) if fast else None
    rec = {
        "step": step, "n": n, "nfree": sum(collfree), "nfast": len(fast),
        "chosen": chosen, "chosen_tail": tail_speed[chosen], "chosen_cost": costs[chosen],
        "best_fast": best_fast,
        "fast_rank": order.index(best_fast) if best_fast is not None else None,
        # per-term delta: which term made fast lose
        "dterm": {k: v[best_fast] - v[chosen] for k, v in terms.items()} if best_fast is not None else None,
    }
    ctx.diag_log.append(rec)

# call site (terms = dict of the per-candidate cost components already summed into costs)
chosen = int(argmin(costs))
_diag_rank(ctx, step, costs, terms, tail_speed, collfree, chosen)
```

Self-check (keep, run once):

```python
class C: diag_rank=True; diag_log=[]
c=C()
_diag_rank(c,84,[1.0,0.9],{"heading":[0.2,0.5],"track":[0.8,0.4]},[0.1,0.7],[True,True],0)
r=c.diag_log[0]; assert r["best_fast"]==1 and abs(r["dterm"]["heading"]-0.3)<1e-9
```

**Gates, in order:**

1. **G0 no-op:** `diag_rank=False` vs current run → bitwise identical actions/costs on 83..94. Fail = tap leaked, revert.
2. **G1 same-call:** assert holds every step (same mask, same n). No cross-batch join, so no "corroborated" claim needed.
3. **G2 classify 84..94:**
   - `nfast==0` at 89..94 → sampling starvation. *Then* run B, diagnostic-only.
   - `nfast>0`, `fast_rank>0`, dominant `dterm` = heading → heading penalty blocks fast. Go to C: finite static cruise gated on heading stall, separate from existing `cos>.7` path.
   - dominant `dterm` = constraint/pre term → matches 85 finding. Inspect constraint scaling. No weight tuning without a second run