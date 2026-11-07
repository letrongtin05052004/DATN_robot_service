**Recommendation:** Reject the thread_local/CostDiag/Adam address-matching design. It is too much machinery for this question. `costs_` is an `Optimizer` member, and `updateControlSequence()` already holds the full post-critic aggregate, gamma term, softmin weights and batch controls in one scope, so there is nothing to match across calls. Since this cpp is being rebuilt anyway, put the tap there (~25 lines, read-only). Run `regenerate_noises: true` once only if the tap shows fast samples missing from the batch (`n_fast==0`). Otherwise skip it.

```cpp
// optimizer.cpp, top
#include <chrono>

// updateControlSequence(), FIRST line (before gamma adds):
  // ponytail: diag tap, read-only, 1Hz, iteration 0 only. Remove after triage.
  const bool diag = [] {
    static auto last = std::chrono::steady_clock::time_point{};
    auto now = std::chrono::steady_clock::now();
    if (now - last < std::chrono::seconds(1)) {return false;}
    last = now; return true;
  }();
  xt::xtensor<float, 1> pre;
  if (diag) {pre = costs_;}  // critics total only

// ...existing gamma + softmax code unchanged...

// AFTER softmaxes computed, BEFORE control_sequence_ assignment:
  if (diag) {
    // ponytail: fast = cvx(:,0) > 0.5*vx_max hardcoded; param if threshold matters
    const float thr = 0.5f * s.constraints.vx_max;
    auto v0 = xt::eval(xt::view(state_.cvx, xt::all(), 0));
    auto fast = xt::eval(v0 > thr);
    const float inf = std::numeric_limits<float>::infinity();
    auto minf = [&](const auto & c, bool want) {
      return xt::amin(xt::where(xt::equal(fast, want), c, inf))();
    };
    const float w_fast = xt::sum(xt::where(fast, softmaxes, 0.0f))();
    const float ess = 1.0f / xt::sum(softmaxes * softmaxes)();
    RCLCPP_INFO(logger_,
      "DIAG n_fast=%d pre[min fast=%.3f slow=%.3f] post[min fast=%.3f slow=%.3f] "
      "gamma_d[mean=%.3f] w_fast=%.3f ess=%.1f B=%zu",
      static_cast<int>(xt::sum(fast)()), minf(pre, true), minf(pre, false),
      minf(costs_, true), minf(costs_, false),
      xt::mean(costs_ - pre)(), w_fast, ess, costs_.size());
  }
```

**Reading:**
- `pre fast < pre slow` but `post fast > post slow`: gamma reverses it. Config issue (`gamma` / `sampling_std`), not critics.