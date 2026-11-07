# Prewritten scalar trial gate

Authority: claude_bounded_penalty_trial_ruling.md. LiDAR only; simulation only.
Correction: baseline strict speed FAIL, not PASS. Baseline nine crawl samples, min 0.258788984 m/s. Baseline gap 0.276622055 m, straight window 15.129 s, three native failures.

Preconditions: exact pre-mask cpp/test restore; native wrapper retained; 89 C++ +134 dynamic +32 manual tests pass. Only config delta: CostDiagCritic.collision_cost 1000000.0 to 1000000000.0. No other weights, geometry, CV, limits, algorithms or safety settings change.

One opposing run. All must pass: zero native optimizer failures; strict speed audit PASS (steady 0.3–0.6 m/s, straight 0.5–0.6 m/s); goal and Home SUCCESS; proactive and coverage PASS; no contact; conservative footprint gap >=0.25 m; no NaN/inf/degenerate weights. Report gap relative baseline-minus-0.03 =0.246622055 too; 0.25 hard gate dominates.

If FAIL: immediately restore 1000000.0, verify source snapshot, no second weight tune. If PASS: stopped, crossing, static, repeated opposing using unchanged original acceptance. Sudden danger crossing keeps intentional stop/yield semantics; zero-failure gate must not erase legitimate danger-stop behavior.

Collision flag geometry unchanged. Extra penalty only pushes colliding samples down when free samples exist.
Weighted mean still gives no guarantee. CM remains the safety layer.
Not a sweep, not deployment, not a physical claim.
