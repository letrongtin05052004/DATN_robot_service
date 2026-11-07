# Native STATIC telemetry verification

Scope: diagnostic-only CostDiagCritic batch telemetry and existing source-extracted diagnostic checker. No controller cost assignment, weight, YAML, guard, topic, or command behavior added.

Authorship: first Gemini API generation timed out after 300 seconds. Compact retry returned model gemini-3.8-flash-n and a draft with incompatible APIs/semantics. Corrected production code and tests were authored locally under explicit parent authorization; do not attribute corrected code to Gemini.

Executed evidence:
- static_native_red.log: diagnostic helper marker absent before production change (exit 1).
- static_native_green.log: STATIC_NATIVE_HELPER_PASS and STAGE_A_DIAG_REGRESSION_PASS (exit 0).
- static_native_tail_mutation_red.log: isolated temporary copy restoring wrong min_tail=speed(1) fails accelerating first-slow/tail-fast assertion; production file never mutated by this check.
- static_native_build.log: colcon build --packages-select adam_corridor_controller --event-handlers console_direct+ succeeded, one package, 14.5 seconds total (exit 0).
- AdamPredictiveCritic and existing failure/raster methods compared byte-identical against static_native_before.cpp. YAML and scripts/dynamic_speed_guard.py hashes match static_native_unchanged_inputs.sha256.

Helper check compiles actual production helper extracted between markers. Covers acceleration metrics, signed reverse, float 0.30 boundary, clamped windows, exact floor(S/stride) indices, early collision stop, nonfinite geometry including unscored endpoint, bad dt/stride/shape-size inputs, and rewind-safe cadence. Source checks assert exactly one native parent call and native free-center/inherited collision dispatch.

Limits: helper collision callback is a mock. No executed native footprint/unknown costmap fixture or bitwise parent/wrapper cost equivalence fixture. Native collision semantics and nonmutation rely on source inspection plus successful ROS package compilation. Runtime latency and actual controller behavior require independent review and preregistered simulation capture; this check cannot certify repaired static speed behavior. elapsed_ms subtracts native parent scoring duration, measures diagnostic work through summary emission; later representative log emission is outside that reported interval.

## Live-invalid snapshot guard repair

First live telemetry showed shape=0, UNKNOWN=1800 for B=1800/S=48. Installed native CostCritic expression `data.costs += std::move(repulsive_cost) * ...` preserves batch index but installed xtensor expression += replaces storage. Pointer equality was therefore an invalid snapshot guard. Removed pointer equality, retained captured snapshot size, dimensions, and B/S shape checks. Parent native score source does not mutate/reorder trajectories.

New executable fixture uses installed xtensor and production-extracted shape expression, proves native-style update changes pointer while preserving expected index costs, asserts shape acceptance and unchanged diagnostics-read costs. static_native_pointer_red.log fails assert(shape) with old pointer guard; static_native_pointer_green.log passes helper and existing regression checks with corrected guard. This is allocation/shape equivalence coverage, not full native footprint or wrapper cost equivalence. Live validity gate still required before any full trial.
