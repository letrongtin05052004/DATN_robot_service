# SDD ledger — plan: outputs/grand_tour_design/HANDOVER_GRAND_TOUR_ACTION_PLAN.md

| Tasks | Interface / constraint | Preflight finding |
|---|---|---|
| 1 | five production files only | Tests must stay unchanged; supplemental tests go in acceptance artifacts. |
| 1 → 2 | source hashes + build | Build DetourGate consumer before lock, preserve both locked .so files. |
| 2 → 3 | frozen code/scenarios/criteria | Hash + mtime before and after run; no edits during run. |
| 3 → 4 | three ordered rounds + every historical attempt | FAIL/INVALID cannot be relabelled PASS. |
| 4 | Claude co-sign | Request verdict from actual Claude, no silent Codex fallback. |

Ruling: Use current ROS2 runtime directory — user prescribed absolute installed simulation paths and only five source files; ROS2 is untracked in parent git, so worktree would omit runtime. Preserve baseline copies rather than move or commit unrelated dirty changes.
Ruling: Latest handover overrides old DESIGN checkpoint count and video requirement; all other locked event criteria remain mandatory.
Ruling: User explicitly requires Claude + Codex; available actual Claude CLI implements step 1, Codex reviews and executes steps 2–4. No unavailable DeepSeek model is impersonated.

Step 1: implementation dispatched to Claude; steps 2–4 pending.

Role correction: user reaffirmed setup roles. Interrupted Claude implementer before any source change (baseline hashes identical). Claude now architect/critic only; DeepSeek actual ds/deepseek-v4.1-flash via existing local 9Router is implementer; Codex orchestrates/verifies.

Final user override: ONLY Codex GPT implements/tests/builds/runs; actual first-party Claude Code architects/reviews/acceptance/final. Stopped DeepSeek PID15704 before response or edits; interrupted legacy architect PID15541 to reissue with mandated read-only tool policy and immutable checkpoint snapshot. No further 9Router calls.
\nUser decision F1: permits updating exactly tests/test_grand_tour_metrics.py and tests/test_grand_tour_scenario.py, production scope stays 5 files.\n
Step1: review1 REQUEST_CHANGES B1–B4; fixed with positive fixture+5 mutations, runtime install symlink proof and pilot2 actor all5 streams; pytest31 PASS, supplementary13 PASS. Review2 pending. Official freeze/run not started.

Review2 REQUEST_CHANGES N1 unconfirmed removal, N2 evidence path collisions, N3 stale command metadata. Fixed all; added CW observed-locked-clear RED->GREEN fix. Fresh pytest33 PASS, supplemental13 PASS. N1 replay old code PASS incorrectly -> new REJECT. C++build unchanged and deployed by symlink; pilot2 all5 streams19.88Hz, GUI viewed by both Codex/Claude. All own pilot processes gone after owned ROSdaemon stop. Review3 pending; still NO official manifest lock/run.

Step2 complete: locked110files at2026-11-05T23:59:48+07, sha67cd02a1855fb431ea6deb42e8a77b9ed251c88d61f194602fd4669582bd82c1.
Step3 attempt10 outputs/grand_tour_acceptance_20261105_235948: FAIL R1 firstCP; R2/R3 NOT_RUN. Freeze110files preserved throughout. RootcauseP01(-2,11.025) equals initialD2spawn requiredhandover. No robot motion, GridBasedno validpath.
Repair after run finished: P01->(-3.5,11.025), checkpoint/actor spawn collision validation; testRED->GREEN; freshpytest34PASS +supp13PASS. REVIEW4 pending. Nextlock must preserve oldmanifest and restartR1; include all10+futureattempts in report.

User explicitly approved P01=(-3.5,11.025), continue acceptance. REVIEW4 had no code defect; requested RED evidence/specack/allround geometry. Provided isolated old-codeRED replay, all3validatePASS, D2fullroute clearance .98/.98/1.48m, S2edge2.03/1.907m. No code edits after REVIEW4. REVIEW4b evidence-only pending.

REVIEW4b APPROVE. New official manifest locked2026-11-06T00:12:19+07 SHAae3409d1b019b8bd61ace2a9b66d0ee78e99c525ea275f1594d6bc2282d2c978,110files. Attempt11 outputs/grand_tour_acceptance_20261106_001219 running R1->R2->R3 singleNav2. P01SUCCEEDED6.41cm; D1/D2triggered, now progressingnorth. No source changes permitted while run active.

Attempt11 complete: R1all9goals, Home8.85cm, path97.04m,duration263.94s. OverallFAIL: person(D2).07127m, wall(D4).04341m; M4feedback27; M5crawl/speed_data/straight_speed/straight_window; D2/D5opposingfail, D1/D3/D4yieldsPASS, all5Evalid. R2/R3NOT_RUN. Freeze110filesverifiedafter. ACCEPTANCE/architecttriage pending; do not mutateYAML/locked.so or softenfloor. Need constraints decision if repairrequiresprotectedconfig.

User requested handover. Stopped implementation; no simulation running at handover. Transparency completed: 11 attempts / 11 rounds / 0 strict PASS. See ../HANDOVER_GRAND_TOUR_CURRENT_STATUS.md. P12 protected-YAML changes are unapproved and unapplied.
