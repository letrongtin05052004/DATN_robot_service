# Bàn giao 2026-11-03 — né tĩnh ROS2

Verdict: CHƯA PASS nghiệm thu. User yêu cầu bàn giao, dừng triển khai tiếp ở trạng thái này.

Workspace /home/tinle/DATN/robot_service/ROS2. LiDAR only. Giữ SmacPlanner2D/RotationShim/MPPI/CV/smoother/CollisionMonitor. Dải .3–.6m/s, thẳng .5–.6; user duyệt tăng tốc lại tối đa1.5s sau actual in-place turn. Không cấp lại ngoại lệ recovery/crawl.

Đã hoàn thành:
- Exact-boundary static speed collector: actual stamped odom + map TF, historical prior cmd, coverage/frame/time/nonfinite validation, raw errors/checkpoint first/atomic finalsave/cleanup. Independent review PASS.
- Audit opt-in restart1.5 with actual angular evidence; default0 unchanged.
- Native CostDiag all1800sample collision mask/speed statistics/cost pre-post at1Hz; native scoreonce/no cost/fail mutation, packagebuild PASS, source review PASS. Fixed false pointer-identity guard using actual installedxtensor RED/GREEN. Not finaloptimizer/percritic decomposition.
- Latest-observed globalplan measurement mode: sameleg/map, receipt AND header <=odom, no futureplan, trace matched index; defaultlegacy unchanged. Original thresholds/exemptions unchanged. 146 Python tests + actualcollector AST checks and independentreview PASS. Prior savedFAIL not relabeled.
- Exact scan/map/TF tracker replay1955frames proves boxcorner pair center jump falsemovingbody; bodycandidate offline rejected dueglobaltiming gate, NOTproduct.

Measured nativev2: bothgoals+HomeSUCCESS; Homeerror4.709cm, point7.335cm. Coveragevalid both, maxgap .03/.04s. Box crossed~.59m/s bothways, paddedgap12.0104/16.4926cm. STILLFAIL outboundstartupcrawl/progressabort and straightwindow2.18s/0s. Startupall1800collisionfree; at84.193 fastcandidate lowestpostCost, so cannotblameCostCritic exclusively. See static_native_v2_analysis.md + live/static_native_v2*.

Rejected trials:
- rotate_to_heading_once false: outbound180walltimeout; restoredtrue.
- earlybody retained<.4/raster-safe radius offline: global293.020 stillEMPTY, no producttrial.
- regenerate_noises true: bothgoalsHomeSUCCESS but crawl bothways, Homegap16.4926->12.2649cm, loopwarnings85->126. Exactsourcefalse restored. See static_noise_trial_analysis.md. No furthernoise/std/weight sweep.

CURRENT SOURCE:
- YAML rotate_to_heading_once:true, regenerate_noises:false.
- scripts/dynamic_speed_guard.py unchanged by static candidates.
- Diagnostic cpp installed/build available; latestplan/restart audit changes saved.
- UNFINISHED static cruise candidate: predictive_gap.hpp now optionaltarget=.40 preserving olddynamicdefault; localhelperpatch and test additions in test_predictive_gap.cpp. 75 standalone C++ tests PASS; bitwise olddefault comparison PASS.
- predictive_critic.cpp EXACT static_cruise_before.cpp: idle .55 objective NOT wired. check_static_cruise_idle.py remains meaningful RED (expected absentbehavior). NO finalpackagebuild/source review/sim forstaticcruise.
- Gemini idle implementation attempts timeout/interrupted; no final response file, no authorclaim. Header mechanicalpatch localauthored; Gemini productidle notcompleted. Agent interrupted forhandoff. No owned simulation processes running (domain81 stop remaining[]); robotwasHome, ownedboxremovedACK, rawbagsflushed. Gazebo/RViz currently stopped. No commits.

NEXT:
1 Read claude_static_cruise_decision.md plus static_cruise_runtime_gate.md, snapshots static_cruise_before.{cpp,hpp} and static_cruise_before_test.cpp. Treat principal code as incomplete sketch; reject claim200guaranteesnativecollisiondominance.
2 Finish bounded idle objective ONLY tracks.empty(), finitepositive target.55 usingexisting signedfirstsecondcost andsamecruiseActive(goal>1.4,cos>.7); nonempty stale/future excluded. Validate shapes/finite. Dynamicdefault .40 unchanged. Gemini preferred; record actualauthorship honestly.
3 GREEN actualidlecheck+unit/defaulttests, buildpackage, independentGPT/Claude review. If abandoningcandidate restore ONLYthreecandidatefiles from snapshots, preservediagnostics/audit/priorwork.
4 One staticpairedtrial in prepared domain82 environment_static_cruise.sh using correctedlatestplan collector, fullruntimeparam/libhash/rawbag. Keeponly ifspeed+goals/Home+coverage+clearance/no regressions allPASS. AnyFAIL revertcandidate, no sweep. Finalacceptance requires3pairedruns unchangedconfig; dynamicacceptance stillunfinished.

Keyledger progress.md, plan docs/superpowers/plans/2026-11-03-static-speed-acceptance.md. Never claim finalPASS fromfunctionalarrival or isolated .59speed. Root/GPT lead, Claudeprincipal, Gemini replacesDeepSeek; noDeepSeek dispatch.
