# Independent paired noise diagnostic verdict

KEEP GATE: FAIL. Revert `regenerate_noises:true` to exact baseline false under principal decision. Reviewer performed read-only log/artifact analysis; no product/control action.

Both goals COMPLETED; exact measured coverage valid. Startup15s stall/progress abort disappeared (baseline1, trial0), native fail headers0 in both. This improvement does not satisfy keep criteria: speed crawl remains, return clearance declines, controller-rate warning count rises.

| Criterion | Baseline v2 false | Trial true | Verdict |
|---|---:|---:|---|
|Controller rate warnings|85|126|FAIL principal no-increase gate|
|Outbound padded clearance|12.010382cm|12.898661cm|Improved|
|Home padded clearance|16.492558cm|12.264939cm|FAIL exact>=baseline; decline4.227619cm|
|Progress abort|1|0|Improved|
|Native fail headers|0|0|No new observed native failure|
|Measured overall speed|FAIL|FAIL|Not accepted|

Trial outbound bounds50.553–77.185,1332rows,head.007,tail.005,maxgap.03,no missing TF; Home78.047–119.541,2074rows,head.013,tail.021,maxgap.03,no missing TF. Outbound audit crawl, straight window5.52s. Home crawl+straight_window, longest2.90s. Gate remains same fixed-per-leg-first-plan collector for paired comparison, including approved actual-turn restart1.5.

## Exact lower-speed counterexamples

- Outbound startup52.42–52.44: min.296865m/s; first row map(7.75533,10.54495), goal12.764m, no actual in-place turn exemption. Goal-send+1.5 deadline52.053; existing audit uses first measured row50.56+1.5=52.06. This counterexample lies outside either deadline.
- Outbound box62.68–63.76: min.120829; additional short crawl groups63.80–63.84 and63.92–63.94. First box group starts map(2.24847,11.56047), far from goal. Total outbound crawl62samples.
- Return post-turn87.50–88.18, plus88.22–88.24: min.203764. Last in_place_turn sample86.00; strict restartdeadline87.50. At87.50 map(−4.7930,11.0283), goal12.8039m, navv.202744/w.216770. Exactly at+1.5s grace ends as specified; not boundary bug.
- Return box99.80–101.32: min.0408224, starts map(1.72511,11.55629). No mere turn restart explanation. Total Home crawl114samples.

Native diagnostic seq13now62.718 measured.263 all1800collision-valid, reaches.3=146/tailfast0. Seq14now63.719 measured.279 all1800valid, reaches.3=1799/tailfast1200. Thus at least one sampled near-box crawl batch contains many valid recovering fast-tail candidates; collision alone cannot explain continued instantaneous low speed. Post-Cost cumulative not final optimizer score; no critic-weight remedy concluded. All observed diagnostic summaries valid shape1/UNKNOWN0.

Noise renewal tests startup-collapse hypothesis and improves that episode in this pair. It shifts other trajectory behavior and fails preregistered keep conditions. No further seed/noise/std/weight sweep justified. Preserve trial artifacts and baseline verdicts; do not keep one-line candidate based only on eliminated progress abort. Principal next decision should treat startup and box/return acceleration as separate remaining mechanisms.
