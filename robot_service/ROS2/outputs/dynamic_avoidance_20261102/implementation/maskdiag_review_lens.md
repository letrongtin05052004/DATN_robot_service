# Bounded mask diagnostic review lens

Preflight only: authoritative `mask_diag_brief.md` read. No source audit or verdict before complete diff/check/report package.

- **Behavior/exception boundary:** original Adam arithmetic/order and native parent sole cost/fail writes unchanged; pre-copy allocation failure still reaches exactly one parent call outside catches; every later diagnostic failure stays contained and cannot abort normal scoring/control.
- **Identity/lifecycle:** shared same-file storage belongs to CriticData/controller owner, not plugin `this`; owner+cost pointer+batch size+unconsumed sequence checked. Wrapper resets each invocation; two iterations at same sim time receive distinct seq. All Adam early exits consume current record and replace last observation with explicit disabled/no_tracks/stale_track/short_horizon status; no stale successful guidance masquerades as current.
- **Native delta math:** protected weight normalized exactly once; C=collision_cost*weight/L, F=max(critical_cost,255)*weight. Float-input tolerance8*FLT_EPSILON*max(abs(pre),abs(post))+1e-3; finite dimensions/power1/enabled/L/separation and zero ambiguity gate validity. Precision1e9 rejects; delta ranges evidence, not independent labels.
- **Meaning:** rank only meaningful completed critic-stage costs; unavailable empty/nonfinite classes explicit. collision_wins requires valid mixed min_coll<=min_free; positive gap<C never wins. Prior observation owner/seq/stamp/age/status explicit; negative/invalid age unavailable; failed wrapper never claims same-cycle Adam evidence.
- **Bounded context/tests:** latch existing actual scored track context only, mark track0/multi-track limit; transitions only actual scored changes, summaries1Hz and native fail headers unthrottled. Source-extracted actual diagnostic functions cover math, ambiguity/precision, wrong identity/consumed/same-time seq, idle replacement, and win boundary; no new YAML/scoring/config/framework changes.

Review once against these load-bearing requirements; no speculative architecture or unrelated code cleanup.
