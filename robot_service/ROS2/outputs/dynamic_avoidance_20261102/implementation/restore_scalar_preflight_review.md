# Independent exact-restore / scalar preflight review

SPEC: PASS
QUALITY: PASS

Scope: exact restore only, not mask implementation or scalar efficacy. Read `gemini_restore_trial_report.json`, `claude_bounded_penalty_trial_ruling.md`, and `scalar_trial_gate.md`. No source/config edits, build, tests, simulation, or agents.

Independent byte comparisons confirm:

- Current `src/adam_corridor_controller/src/predictive_critic.cpp` exactly equals `predictive_critic_before_maskdiag.cpp`; SHA256 `c0bd395bec6e4964e166aaa89615987ff0ea42c35fe90a12cfb941b724b74e2d`.
- Current `tests/check_batch_diagnostics.py` exactly equals initial literal `prompt` FILE segment from `gemini_maskdiag_worker.py`: parsed Python AST, `ast.literal_eval(prompt)`, split exact `FILE tests/check_batch_diagnostics.py\n`, compare segment through prompt EOF. SHA256 `71328116c98e027074af557ea9ce683df217032023a45ee85aa74ae543c43e00`;378lines. Matches restoration report.
- Restored source retains one AdamPredictiveCritic and one validated CostDiagCritic wrapper with exactly one parent `CostCritic::score(data);`. No NativeMaskRecord, g_diag_sync, or computeNativeClassification remain.
- Centered YAML still uses one CostDiagCritic at original index1 with `collision_cost: 1000000.0`; scalar has not changed at review time.

Prewritten gate explicitly corrects Claude ruling baseline strict-speed PASS to FAIL: nine crawl samples, minimum0.258788984m/s. It preserves strict steady0.3–0.6 and straight0.5–0.6 acceptance; zero native failures, goal/Home/coverage/proactive/contact/gap/finite-weight requirements remain gates. Baseline correction is material and correctly recorded before trial. No causal proof or physical guarantee claimed.

Restore source/test/config preflight PASS only. Root is independently running build and89+134+32checks; this review does not claim those results or authorize starting trial before they pass. No mask work reopened. Any later scalar trial must follow recorded gate and restore1e6 on failure, with no second tune.
