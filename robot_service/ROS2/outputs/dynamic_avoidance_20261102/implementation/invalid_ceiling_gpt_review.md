# Independent invalid-lane ceiling source review

SPEC: PASS
QUALITY: PASS

Scope: `claude_probe_failure_decision.md`, `invalid_ceiling.diff`, current caller/scoring loop, existing commit lifecycle helpers, `tests/check_invalid_ceiling.py`, and retained red/green evidence. No edits, build/test rerun, simulation, or agents.

Invalid matched commit now preserves reuseCommit returned side/distance, including all-blocked committed lane instead of default .80. `preferred_ceiling` defaults false and is enabled only for matched invalid nonzero-axis track. Scoring accepts valid preference or ceiling, still requiring original passingCorridor with committed state. Thus expired/lost/reset/unmatched track never creates a ceiling, and body behind gate disables it. Existing TTL/goal/rewind/track gates and live/anchored references remain unchanged.

Invalid ceiling executes only existing overshoot computation/weight. Deficit block and heading accumulation require preferred_valid; heading sum stays0 for invalid. Cruise/passing/deadline gates continue requiring preferred_valid. No invalid-lane attraction added. Valid path retains original calculations, sample order, and cost addition. Native CostDiag, physical gap/CV, controls, safety margins, weights and YAML are outside diff and unchanged by this patch. No production C++ file/CMake target or new diagnostics added.

Focused Python checker extracts actual production per-track scoring loop into temporary C++ harness and uses real predictive_gap helpers. It asserts invalid committed ceiling produces overshoot>0 with deficit=heading=0; no-ceiling case0; body-behind0; valid case retains heading attraction and overshoot. It also checks all-blocked reuse retains committed side/.70distance. `ceiling_red.log` records the first invalid-only assertion failing before fix. `ceiling_green.log`/implementer report record successful package verification with90tests,0errors,0failures,0skips; root owns fresh build/focused checks. Existing lifecycle tests retained rather than copied into new framework.

Runtime gate correctly states best sampled overshoot0 does not prove scoring absent: successful restraint can yield0. Extracted-loop regression verifies path; one bounded scenario tests hypothesis under original strict speed/straight, coverage, goal/Home, contact and gap gates. No unsupported deterministic cross-restart seed claim. Source approval does not establish hypothesis or simulation acceptance; follow written falsifier/revert path without stacking.

No blocking finding within requested scope.
