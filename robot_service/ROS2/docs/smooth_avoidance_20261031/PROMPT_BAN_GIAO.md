# Prompt bàn giao ADAM — 31/10/2026

Bạn tiếp nhận công việc ROS2/Gazebo cho robot ADAM. Trao đổi bằng tiếng Việt. Đọc tài liệu này và các file thực tế trước khi sửa/chạy. Đừng suy diễn rằng những phần chưa kiểm chứng đã hoàn thành.

## 1. Yêu cầu và trạng thái dừng

Người dùng muốn ADAM chủ động né người đang di chuyển, mượt hơn; hiện vật tĩnh đôi lúc vẫn khiến robot khựng và người từ xa khiến robot dừng sớm. Yêu cầu trước đó: tốc độ thẳng thông thường khoảng0,5–0,6m/s, giảm khi cua/né; sai số độc lập sau tới đích |ΔX|,|ΔY| <15cm; về Home đúng góc. Người dùng vừa yêu cầu **ngừng hoạt động và bàn giao cho AI khác**. Không tự tiếp tục chạy thử trước khi người dùng giao tiếp tục.

ĐÃ DỪNG: không còn test runner; robot đứng yên; Gazebo đã **pause=True, RPC xác nhận thành công**. Giữ nguyên scene. File `STOP_STATE.json` ghi trạng thái. Vị trí cuối Gazebo world: x=8,0086177259533m, y=10,539824539374322m, z≈0; Home đặt(8;10,5;0)m/yawπ. Lượt Home cuối sai số X+0,8618cm/Y+3,9825cm/yaw−0,2904°. Gazebo/RViz và ROS nodes được giữ mở, dashboard đang đóng. Bốn người random đã gỡ tạm để test có kiểm soát, chưa khôi phục.

Workspace: `/home/tinle/DATN/robot_service/ROS2`.
Chỉ sửa `ROS2/**`; không đụng ứng dụng ngoài hay `.ai-flow/**`, không reset/revert thay đổi ngoài phạm vi. Đọc `/home/tinle/DATN/robot_service/ROS2/AGENTS.md`. Quy định inspect-only cũ đã được người dùng cho phép ghi đè đối với việc mô phỏng/Nav2 này. User từng cho phép agent chính thiết kế/triển khai khi9Router không dùng được. Chưa gọi Claude/DeepSeek/Gemini qua9Router, không nhận đã gọi. Nếu dùng đa agent phải xác minh công cụ và đúng phân công người dùng.

## 2. Ràng buộc bắt buộc

- ADAM chỉ mô phỏng trên ROS2 Jazzy/Gazebo Harmonic. Không gửi `cmd_vel` trực tiếp; mọi chuyển động qua Backend→Nav2→velocity smoother→collision monitor→bridge/Gazebo.
- Ground truth Gazebo chỉ dùng audit và điều khiển/timing NPC, KHÔNG làm đầu vào planner/controller/guard của ADAM.
- Không tắt collision checks, giảm footprint hay giảm tiêu chí để làm test PASS. Không teleport robot, không reset world/định vị để xóa lỗi. AMCL không chạy cùng SLAM Toolbox.
- Giữ geometry/world/map/tỉ lệ/hệ tọa độ/10 vật cản tĩnh/vách HOME ROBOT. Không thay hành lang bằng mô hình phỏng đoán.
- Bắc2,40m; Đông/Tây1,92m; ban công1,35m. Home map/world(8,10.5,0),yawπ; marker odom origin không phải Home.
- Khi restart, chỉ signal tiến trình đã kiểm tra cmdline và PGID, không dùng PID cũ một cách mù quáng. Sau thay đổi phải phân biệt mã nguồn và mã đã nạp vào tiến trình.

## 3. Môi trường và runtime cuối

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74
export GZ_PARTITION=adam_manual_validation_20261031
export FASTDDS_BUILTIN_TRANSPORTS=UDPv4
export DISPLAY=:1
```

Python hệ thống3.12, không pip đè apt. gz-sim8/transport13/msgs10.

Metadata: `docs/smooth_avoidance_20261031/runtime_processes.json`.
- Gazebo server7786/GUI7788, world `iuh_x03_world`, robot `adam_robot` (phải xác minh lại PID khi tiếp nhận).
- Nav2 V9 launch96064, owns guard +7 servers +lifecycle manager.
- ROS input recovery launch95892: bridge, robot_state_publisher, EKF, map_server, AMCL, lifecycle localization.
- RViz78187; Home landmark node79828 (xác minh lại).
- Launch centered gốc7494 và bridge/EKF/AMCL gốc đã mất trước run10. Nguyên nhân CHƯA xác minh. Không tiếp tục giả định chúng tồn tại.
- Đã khôi phục bằng `docs/smooth_avoidance_20261031/recover_ros_inputs.launch.py`, KHÔNG khởi Gazebo/spawn/teleport. AMCL dùng Home prior đã cấu hình khi robot vừa HomeSUCCEEDED; không lấyGT làminitialpose. Đây là **segment định vị mới**, EKF cũng khởi tạo lại. Không nói duy trì localization xuyên sự cố, không coi V8→V9 là A/B chỉ thay controller.
- Mô phỏng đang PAUSED do yêu cầu ngừng; sim-clock không tăng. Readiness có thể báo stale khi pause. Khi user cho tiếp tục, unpause có chủ ý rồi đợi clock/TF/scan/map/servers hợp lệ; đừng reset robot vì readiness đang paused.

World `src/adam_bringup/worlds/iuh_x03_realistic.sdf` SHA256 `f6f66732e72c0b6b853131f8ee6167d6a92f45063791270a79e32473ffc4f45a`.
Map `iuh_x03_measured` PGM SHA256 `ccee864b455c8a8f37ca0c6e4d29550e99b553855936edd44021af48970d73f5`.

10 fixture manifests dưới `outputs/manual_static_random/`:
`20261031_seed31031/scenario.json` (01..08), `20261031_balcony_center/scenario.json` (R09), `20261031_ptn_co_dien_tu_block/scenario.json` (R10). Các manifest fullblock/autoHome khác là lịch sử, không phải toàn bộ còn trong scene. Không xóa fixtures để làm test dễ.

## 4. Kiến trúc hiện tại và thay đổi chính

`src/adam_bringup/config/nav2_iuh_centered.yaml`:
- FollowPath=RotationShimController, primaryMPPI chạy liên tục; bỏ switch RPP/MPPI giữa hành lang.
- 20Hz, dt.05×32steps=horizon1.6s, batch1800, iteration2, vmax.6m/s, vmin−.1, wzmax.6, accel.4/decel−.5, angularaccel.8.
- velocity_smoother.scale_velocities=false; trước true gây thiếu linear speed lúc đánh lái.
- goalXYtol.06m/yaw.025rad; audit GT15cm/trục vẫn độc lập. Footprint.52×.50m +padding.01 → audit.54×.52m.
- CostCritic weight6/collision1e6/footprinttrue; PathFollow10, PathAlign4, Goal8. Inflation2.5/scaling3, local6×6/update8Hz. Smac2D replan2Hz.
- CollisionMonitor rawscan +Approach1.2s vẫn bật.

`config/nav_to_pose_stall_watchdog.xml`: replan2Hz, FollowPath, recoveryWait.25; bỏ mandatorywait8s/PathLongerOnApproach/switch. Backend vẫn20cm/20simsec→cancel→settle→Home; Home success+settled→clearbothcostmaps và chờACK+fresh scan/grids trước goalmới. Không sửa bỏ chính sách này.

`scripts/dynamic_speed_guard.py`:
LiDAR clusters/leg fitting +TF exactstampqueue +map structuralrejection +odomtracker; dedup.42m. Guardcap.5/.4/.3 theo nguycơ,nearstop chỉimminent<.8m. Releasecap tăng dần.4m/s². KhôngGT/khôngcmdvel.
Publishes `/dynamic_obstacle_predictions` softfutureR.75/horizon1.2s, `/dynamic_obstacle_bodies` currenthardR.4, `/dynamic_obstacle_tracks` Float64MultiArray frameodom `[stamp,x,y,vx,vy,confirmation_age...]`,max24,TTL.6; diagnostic `/dynamic_speed_guard/state`.

`src/adam_corridor_controller/src/prediction_layer.cpp`: future soft120 maxmerge, currentbodyhardR.4, không downgrade rawlethal; floatwidth.8 accept≤.8001.

`src/adam_corridor_controller/src/predictive_critic.cpp` +`include/.../predictive_gap.hpp` +`test/test_predictive_gap.cpp`:
Custom MPPI critic so pose robot với vị trí người **cùng thời điểm tương lai**, nhận tracks odom từLiDAR; finite passing-side commitment theo trục vận tốc ưu thế người. V9 thêm `passingHeadingPenalty`: khi đã lệch bên.45–.75m thì endpoint ưu tiên quay song song hành lang, weight12. Sửa V8 lách xuống sát tường rồi phanh/quay lại. Không override physicalcollisionflags hay gửi velocity. Plugin `mppi_critics.xml`,library `adam_predictive_critic`,CMake/deps cập nhật,-O3.

## 5. CẢNH BÁO SOURCE KHÁC RUNTIME — việc dở mới nhất

Runtime96064 vẫn nạp **guard V9 cũ** khi launch. Source `scripts/dynamic_speed_guard.py` đã sửa tiếp nhưng **CHƯA restart guard/chưa test robot với bản lọc mới**:
- Thêm `rectangular_corner(part)` và `straight_surface(part)` để loại 2 mặt hộp vuông/đoạn thẳng nhiễu trước fitcircle; fallback cylinder cần curvature thực.
- Unit `tests/check_dynamic_scenarios.py`21testsPASS, gồm noisy straightface/rightangle/curvedleg.
- Offline replay359 rawscan quanh fixture R02 bằng `replay_shape_probe.py`: V9 có101bodyhypotheses/27movingboxhypotheses; candidate còn61/11. **Cải thiện nhưng CHƯA hết nhầm và CHƯA biết có bỏ sót người thật không**. Không nhận đã giải quyết hoàn toàn.
- Rawdata `static_scan_probe.json`, result `shape_probe_result.json`. Tọa độ hộp trong replay CHỈ audit, không đưa vào guard.
- Backup V9guard/config/critic trong `v9_source/`; V8 trong `v8_source/` và `nav2_v8.yaml`. Muốn giữ cấu hình đã kiểm chứng thì rollback riêng lọc mới theo backup, không revert toàn bộ workspace.

`scripts/dynamic_scenarios.py` mới thêm `start_new_session=True` cho RPC worker và subprocess `gz service` để cô lập processgroup. Một số shell chứa chuỗi test đã exit143 sau runner kết thúc dù reportPASS, nên việc nối staticrun không thực hiện; nguyên nhân tín hiệu chưa xác minh chắc chắn. Không nói đây chắc chắn là nguyên nhân mất ROSgốc. Read-only `rpc_shutdown_probe.json`2lầnPASS: scene15models, processgroupworker riêng, parent sống sauclose. **Chưa chạy lại robot/dashboard với isolation mới**.

## 6. Kết quả thực đo — không chỉ SUCCEEDED

Mọi thư mục dưới `docs/smooth_avoidance_20261031/`. Giữ nguyên các FAIL/INFRA, không ghi đè run cũ.

- `dynamic_run08` V8 opposing: safety+accuracyPASS; human gap18.10cm,contact0,dừng1.881simsec gần người. `active_avoidance.json`false: robot gần như đứng lúc hai bên ngang nhau. Staticgap2.37cm. Không gọi là vượt liên tục/mượt.
- `dynamic_run09` V8 crossing: gap39.01cm,contact0,dừng1.88s; staticgap30.95cm; Home dx+5.20cm,dy+1.91cm,yaw−.92°.
- `dynamic_run10`: INFRA_FAILURE trước robotaction vì bridge/EKF/AMCL mất. Report đã ghi rõ; không tính đánh giácontroller.
- **`dynamic_run11` V9 opposing: all_pass=true; activecrossover=true. Tại lúc ngang người cả hai active, ADAM.333m/s; minimum human gap25.83cm; dừng gần người0s; contact0; scanTF100%. Staticgap7.69cm. Goal dx+6.03cm,dy+4.54cm. Home dx+4.09cm,dy+3.74cm,yaw−.651°.** Có1recovery ở đoạn fixtureR02 SAU đãvượtngười, không nói cả tuyếnmượt/khôngrecovery. `encounter.png` đã render/view kiểm tra. Đây là bằng chứng chủ động né ngượcchiều trong1trial, chưa đủ kết luận nhiều người.
- **`dynamic_run12` V9 crossing: all_pass=true; human gap25.76cm,contact0; metric dừng gần người1.218s (analyze_encounter khác cửa sổ outbound=.964s); staticgap31.90cm; activecrossover=false: khi ADAM vượt trụcx người đã đi xong.** Tình huống này vẫn nhường/ngắt ngắn; không nói luôn né liên tục. Goal dx+4.42cm,dy+1.03cm; Home dx+.41cm,dy+5.43cm,yaw−.860°.
- **`static_run04` V9 (guardcũ): PASS**, tớiX03.02A25.645simsec,mean moving.512m/s,max.602,0recovery,staticgap25.91cm,dx+2.84cm,dy−5.04cm. VềHome30.013simsec,meanmoving.497m/s,0recovery,staticgap8.23cm,dx+.862cm,dy+3.982cm,yaw−.290°. Dừng xa đích3.752s gồm xoay đầu/đoạnkhựng; không nói toàn tuyến không dừng.
- static_run03 nhanh.514m/s làV2 cũ, không gán choV9. Runs01..07 cócácFAILclearance/infra trướcV8,giữrawlogs.
- V9 buildPASS/CTest38tests0fail (`build_v9.log`,`test_results_v9.txt`), TRƯỚC guardfilter/RPCisolation mới. Pythondynamic21PASS cho sourcefilter mới. Các bộ trước đó dashboard10/manual31/random7PASS, không thay thế livevalidationfinal.
- **Chưa có random4people navigation test trênV9 hay filter mới**. Không lấy report randomnav02 cũ làm thành tích hiện tại.

Scripts audit: `analyze_encounter.py`, `audit_dynamic_static.py`, `analyze_motion.py`, `plot_encounter.py`. Staticgap là signed footprint box.54×.52 đối worldcollisionboxes+10manifests,sample_stride2; human gap dùng vòngR.25 và robot orientedrectangle; contact0 vẫn cần geometricgap độc lập. Tất cả là mẫu rời rạc, không chứng minh liên tục tuyệt đối.
`target_actual.csv`/`TARGET_ACTUAL.md` được tạo bằng `summarize_results.py`; lần tạo gần nhất CHƯA chắc gồmrun12/static04, nên regenerate khiusercho tiếp tục. Groundtruth đosauđứngyên làactual, Δ=actual−target, cm; yawđộwrap±180; Zmốc0 tại base_footprint/sàn. Không trộn world/map/odom.

## 7. Crowd/dashboard đã có trước đó

- `src/adam_dynamic_obstacles/src/wander.cpp`, `wander_grid.hpp`,lib`libadam_dynamic_wander_v6.so`: NPC randomonlineA*/LOS với grid đo, tránh10fixtures/robot/người, seedriêng,tốc.25–.50m/s,randomdwell/targets. Không fixedloop. Grid/GT chỉ điều khiểnNPC.
- `scripts/crowd_scenarios.py`: makegrid,crowd(count,seed,robotxy),model_sdf,fresh_robot.
- `scripts/crowd_dashboard.py`: CrowdControlasync create/pause/resume/remove/randomize1..6; confirmfresh telemetrytừngngười vàrollbackpartialspawn.
- 4modelnhóm`adam_dynamic_crowd_01`..04 đãgỡtạm. Manifestseed3103101: `outputs/random_crowd/crowd_latest.json`. Controlled finiteperson models đãgỡ khirunner cleanup; scene cuối RPC15models.
- Dashboard`manual_room_test.py`/`run_manual_room_test.sh`: phòng/Home bấtcứlúc,cancel,CSVtargetactual; số người và nútChonhómđibộ/Tạmdừngnhóm. TẠMĐÓNG. Saukhihoànthànhngườikếtiếp phải khôiphục4paused/mởdashboard,chứ hiệnchưa sẵnsàng testtay.
- Home landmark `scripts/home_landmark.py`,models/home_robot,HOME ROBOT MarkerArray`/adam/home_marker`; không thayvách.

## 8. Khi user cho phép tiếp tục — trình tự đề nghị

1. Đọc file,kiểmtra processmetadata/sourcebackup/thayđổi; userđãdừng nên đừng chạygoalchỉvì đọc prompt. Khi nhận lệnh tiếp tục,mới unpause và chờ inputsfresh.
2. Quyếtđịnh giữV9guardđãđo hay hoànthiệnfiltermới. Replayrawscan, thêmtest cóýnghĩa; phải chứngminh giữnhậnngườitrongopposing/crossingtrướckếtluận. Đừng bỏrawobstaclelayer/collisionmonitor đểgiảmcảnảo.
3. Nếu thayguard,cầnrestartchỉlaunchNav2 cókiểmtra identity/đứngyên,khôngstop recoveryinputs/Gazebo. Cậpnhậtmetadata. Thử thưmụcMỚI: `test_dynamic_navigation.py --run --person --cases opposing --output-dir docs/smooth_avoidance_20261031/dynamic_run13` rồi crossingrunmới và staticregressionrunmới. Đừngchạygoal/testsong songdashboard.
4. Test controlled sànglọcPASS rồi restore4paused bằngCrowdControl và chạy random3goals `pho_truong_khoa_a ptn_do_luong home` qua `test_random_crowd_navigation.py --run --goals ... --output-dir .../crowd_run01`. Auditcontact/gap/sai số/stop/recoveries; failfastgiữlog,khôngxóastatic.
5. Build/testfinal phùhợp3packages; sao lưuconfig/sourcehash,viếtREPORT rõđã/chưatest,regeneratetargetactual/plot. World/maphashgiữnguyên.
6. Mở`bash scripts/run_manual_room_test.sh` detached với env trên,attach existing Gazebo,khôngstartsim mới. Copy3fixturemanifests/crowdmanifestvàupdatesessionpointers ở docs smooth/random/pedestrian/dynamic/auto_home/home_costmap. TestTKresume/pause4người;đểpausedchousertest.
7. Kiểmtra oneguard,solecmd_velpublishercollision_monitor,AMCLnoSLAM,10static/Home/mapworldunchanged. Không gọi hoàn tất chỉvì NavigateToPoseSUCCEEDED.

## 9. Tài liệu phụ

`CONTEXT.md`: kiến trúc và nguồn chính Nav2Jazzy; `PROMPT_LICH_SU_DEN_V8.md`: lịch sử cũ nhiều mốc lỗi thời, ưu tiên promptnày và dữ liệu thực tế. Chưa có REPORTfinalvì userdừng trước khi hoàn tất.

Nếu cần ảnh UI, xácminh exactwindowtitle/id bằngxwininfo/xprop rồi dùng `docs/pedestrian_dashboard_20261031/capture_window.py` (XComposite exactwindow). Không chụpdesktop toànmàn hình bằngImageGrab. Không để lộ cửasổ riêngtư.
