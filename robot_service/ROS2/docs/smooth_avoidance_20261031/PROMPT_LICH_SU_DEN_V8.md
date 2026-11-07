### ƯU TIÊN MỚI NHẤT V8 — ĐÃ CÓ VƯỢT NGƯỜI ĐANG CHẠY, CHỜ CHỐT KẾT QUẢ

V7 dynamic_run07 FAIL; V8 chỉ đổi cấu hình từV7: controller20Hz/model_dt.05,time_steps32(horizon1.6s),batch1800,iteration2,velocity_smoother.scale_velocities=FALSE. Giữtime-awarecritic/sideaxisfixed/hardbody.4/forecastsoft120.

Runtime V8 metadata trong runtime_processes.json; Nav2V8đangchạy. dynamic_run08(OPPOSING) ĐANG chạy qua test_dynamic_navigation.py. Quan sátlog t18040.605: robot(5.76,10.22),người(5.9719,11.025),elapsed9.24/12.667 ACTIVE → robotđãvượt người khi còndi chuyển. t18051robotx1.14đangtiếptụcđích, chưa cómetrics/finalreportlúcghi. CHƯA kết luậnPASS khi chưa chốt min gap/contact/goal+Home.

Việc ngay: chờrun08kếtthúc,analyze_encounter.py; nếuPASS+activecrossover thìFREEZEV8, chạycontrolledCROSSINGthưmụcmới,staticregressionV8,khôiphục4crowdpaused/dashboard. Không áp dụngýđịnhtuningV9nếukhôngcófailuremới. Không resetworld/robot.

### ƯU TIÊN CẬP NHẬT V7
- V6 dynamic_run06 vẫnFAIL. HomeSUCCEEDED −7.10cm,+2.51cm. Diagnostic xác nhận CPPcritic có nhậntracks/age/frameđúng; khônglàlỗiwire.
- Sửa sidecommit: bênné trước đó tính theoheadingrobot tức thời nên robotxoaynhẹđãflipsign. V7 dùng trụcưu thế vận tốcngười (snapX/Y nếu dominant>2×other, phùhợphànhlangthẳng), khôngtheomũirobot. Skip sidebias khi velocitydiagonaluncertain;time-awarecostvẫnhoạtđộng.
- V7 controller15Hz,model_dt1/15,time_steps48(horizon3.2s),batch1400,iteration_count2;customcriticđặtCUỐIdanhsách đểdiagnosefullcost. Đã thêm logbesttrajectorycost/end/cwz0 vàrobotyaw. Vẫngiữphysicalcollision/footprint vàhardobservedbody.4,softfuture.75/mark120.
- Nav2V6PID91817đãdừng. **BuildV7đang/đãchạy build_v7.log; chưalaunchV7**. Chờbuildxong,copy nav2_v7_candidate.yaml→sourceconfig,launchmapping_navigationvàmới,cậpnhậtruntime_processes.json;runthưmụcMỚIdynamic_run07.
- NhớusercầnchủđộngpassngườikhiACTIVE, khôngchỉdừng rồiđi; vẫn chưađạt, chưa được kếtluậnxong.

### Trạng thái mới hơn V5
- dynamic_run05 (V5) đã FAIL khoảng hở<2cm; Home cleanupSUCCEEDED sai sốX−6.34cm,Y+.61cm. Không va chạm người. Không được nói dynamicPASS.
- Đã sửa tracker chốngduplicate và thêmcritic, nhưng V5vẫn đi về phía trên/hướngngười. Đang build **V6**: cùngtime-awarecritic + costưu tiên duy trìbênné đối vớingười ngượcchiều từ4.5m; weight35,targetlateral.80m,finitecostkhôngoverridewall. ThêmRCLCPPdiagnostic1simsec báoreceived/tracks/age/robot/traj/firsttrack đểxácnhậnwireframe.
- V5 Nav2PID90664 đãdừng khirobotđứngyên. BuildV6đang/đãchạy build_v6.log. Chưa nạpnav2_v6_candidate.yaml vàoSOURCE/chưa khởiNav2V6. Cầnxembuildxong rồi copycandidate vào nav2_iuh_centered.yaml,launch mới,metadata, test dynamic_run06.
- HàmRPCsceneCLI đã xong/rerun4/5khôngtimeout trướcgoal. ModeledbodyR.4/futureSoftR.75 vẫn nhưV5,mark120. Time-awarecriticpersonradius.3,gapcritical.1,weight20,sidepriority35.

## CẬP NHẬT MỚI NHẤT — V5 (ưu tiên phần này khi khác nội dung bên dưới)

User yêu cầu tiếp tục và lưu prompt nếu quota gần hết. Prompt đã lưu; tiếp tục kiểm chứng, chưa nói đã xong.

- RPC scene đã sửa trong dynamic_scenarios.worker.scene(): native C++ CLI `gz service ... scene/info` + protobuf Parse, chỉ retry read-only2lần. Kiểm tra3lần đọc scene thành công khoảng0.4s/lần. Mutations không blindretry.
- dynamic_run04 (V4) vẫn FAIL gap<2cm, contact0, dữ liệu cho thấy detectđúng nhưng quỹ đạo khôngné sớm; cóhai bodyhypotheses của cùngngười, mộtghostlệch0.3m làm méo vùngđi.
- V5 đã thêm **AdamPredictiveCritic** choMPPI, score từngrobotcandidate vs position người cùngfuture timestamp trongodom. `src/adam_corridor_controller/src/predictive_critic.cpp`, `include/.../predictive_gap.hpp`, `mppi_critics.xml`, CMake/package depsnav2_mppi_controller; unit `test_predictive_gap.cpp`.
- Critic subscribes `/dynamic_obstacle_tracks` Float64MultiArray: labeldim0=odom,data=[stamp_s, x,y,vx,vy,confirmation_age...],max24tracks. Producer dynamic_speed_guard từLiDARtrackerwas_moving. Cost20,preferredclearance.70m,critical.10m,personradius.30m,TTL.6. NoGT/no cmd_vel; không override physical collision failflag.
- V5 giảmfuturecost120,giữfutureCspaceR.75/currentbodyhardR.4; MPPI64steps×.05,batch1400. Tracker sortcandidates theo predictionresidual và bỏduplicatewithin.42m trước khi sinhtrack mới. Tests17PythonPASS, thêm2test chốngghost. BodyR.4messagefloat.8 đượcaccept với upper>.8001.
- V5 YAML đã copy vào SOURCE. C++buildV5PASS. CTest đang/từng chạy docs/smooth_avoidance_20261031/tests_v5.log, kiểm tra kết quả.
- **Runtime hiện tại Nav2launchPID90664** (kiểm traidentity trước signal); guardownedbylaunch, runtime_processes.json đã cậpnhật. V4launch90664? Không: V4cũPID89325 đãdừng, V5mới90664.
- **Đang chạy controlled opposing dynamic_run05** qua scripts/test_dynamic_navigation.py --run --person --cases opposing. Phải kiểm tra process/log/report trước mọiaction tiếp theo. Nếuchưa xong thìkhông chạy thêmgoal/test/dashboard. Mainlog dynamic_run05.log. NếuPASS dùng analyze_encounter.py đểxácnhận activecrossover, không chỉ SUCCEEDED.
- Chưa testcrossing/V5staticregression/randomcrowd trên cấu hình cuối. 4crowd vẫn đãgỡ tạm, cần tạo lạipaused và mở dashboard cuối.
- StaticRun03PASS nhanh là V2, KHÔNG gán số23.44sec cho V5 khi chưa test. DynamicRun01/02/04đềuFAILgapsmall, Run03RPCinfraFAIL; giữlogs.

Tiếp tục công việc ADAM bằng tiếng Việt trong /home/tinle/DATN/robot_service/ROS2.

Mục tiêu chưa xong: user thấy robot chỉ dừng trước người, vật tĩnh cũng khựng/chậm. Cần chứng minh robot đi vòng vượt người khi người còn chuyển động, ít dừng/phục hồi; giữ an toàn và sai số |X|,|Y|<15cm. User đồng ý agent chính tự thiết kế/coding khi9Router không dùng được. Không tự nhận đã gọi Claude/DeepSeek. Chỉ sửa ROS2/**, không .ai-flow hoặc app ngoài.

Ràng buộc: không publish cmd_vel trực tiếp; mọi chuyển động robot qua Backend/Nav2/smoother/collision_monitor. Không GT để điều khiển ADAM (chỉaudit và điều khiển NPC). Không AMCL+SLAM; không teleport/reset định vị robot. Giữ world/map/tỉ lệ/10khối tĩnh/vách HOME ROBOT. Home world/map(8,10.5,0),yawπ. Native simulatorPID7786/GUIPID7788 giữ nguyên; AMCL/EKF do launch centered cũ giữ nguyên.

Môi trường: source /opt/ros/jazzy/setup.bash;source install/setup.bash; ROS_DOMAIN_ID=74,GZ_PARTITION=adam_manual_validation_20261031,FASTDDS_BUILTIN_TRANSPORTS=UDPv4,DISPLAY=:1. Python hệ thống3.12. Đọc AGENTS.md áp dụng.

Đã triển khai trước task này: nhóm4người random online mặc định, dashboard chọn1..6, pause/resume/remove/randomize; WanderV6/libadam_dynamic_wander_v6.so, seed/grid/điểm đặt ở outputs/random_crowd/crowd_latest.json. Chuyển động NPC A* trong grid hành lang/10manifest tĩnh, chọn đích/tốc độ mới runtime, nhường robot/người khác. Dữ liệu gốc docs/random_crowd_20261031. Các model nhóm đã GỠ TẠM để chạy controlled tests; cần tạo lại4người và mở dashboard cuối task. Model V5 hữu hạn dùng cho controlled tests có contact physics counters, first10 telemetry; WaveV6 bổ sung8fields. RPC whitelist chỉownedmodels, giữ10static vàHome.

Thay đổi task smooth (trong source hiện tại là V4, chưa chứng minh dynamic PASS):
- nav2_iuh_centered.yaml: FollowPath=RotationShim(primary MPPI) chạy liên tục, không switch RPP/MPPI giữa hành lang. MPPImax.6m/s,wz.6,ax.4/decel-.5,48steps×.05,batch1800; CostCritic6,PathFollow10/offset16,PathAlign4,GoalCritic8,GoalAngle2. Cho phép vx_min=-.10 để cănHome. XYtol6cm,yaw.025rad; vẫn đo world-error15cm/trục độc lập. Inflation radius2.5,cost_scaling3.0; local6×6m/update8Hz; smoother scale_velocities=true. Giữ footprint và collision checks.
- BT nav_to_pose_stall_watchdog.xml: replan2Hz, FollowPath cố định, bỏ wait8s/PathLongerOnApproach, chỉrecoveryWait.25. Dashboard watchdog20cm/20simsec vàHome resetbothcostmaps vẫn giữ.
- dynamic_speed_guard.py: cap.3/.4/.5 theo khoảng cách khi nguy cơ; gần-dừng.001 chỉdistance<.8/TTC<1.5s; releasecap tăng dần.4m/s². LuônFollowPath MPPI. ForecastGridCells /dynamic_obstacle_predictions horizon1.2s, movingdiameter1.5m (configuration-space softcost), stopped.6m. Current observed body /dynamic_obstacle_bodies diameter.80m khi was_moving; body centres từLiDAR tracker, khôngGT. Diagnostics cóobserved_bodies,forecast_width_m,controller_kind.
- prediction_layer.cpp: future soft gradedmark_cost245 (<=252), merge max đểkhôngdowngrade rawlethal; current body reconstruction hardR.4 fromseparateGridCells,TTL.6. Rejectbodywidth>.8001 (float.8 epsilon quan trọng). Tests coverfutureSoft/bodyHard/expiry/rawphysicalpreserved.
- Tests check_scene/manual/dynamic updated meaningful contracts; all CTest3packagesPASS in tests_v4.log (beforefinalcopiedcandidateXY.06/cost245 need rerunfinal oncefrozen).
- test_random_crowd_navigation.py thêm --static, robot_samples.json. test_dynamic_navigation.py Audit chấp nhậntelemetry>=10 và ghi audit_map_from_odom đểsoBodycentre vớiGT. analyze_motion.py auditOBBrobot-vsstatic boxes; analyze_encounter.py xác nhậncrossoverrobot/ngườix khi người active + robotv>.1.

Bằng chứng:
- static_run01(V1): tớiX03.02A45.985simsec, movingmean.231m/s,max.297,0recovery; vềHome61.345simsec. Chậm.
- static_run03(V2): tớiX03.02A23.44simsec,movingmean.514,max.600,0recovery,minstaticgap23.46cm;Home29.458simsec,mean.507,0recovery,minstaticgap10.15cm; goalerrors<15cm. PASS. static_run02 làRPCdiscoveryINFRA_FAILURE, khôngrobotaction.
- dynamic_run01(V2,nohardbody): FAIL opposing gap1.45cm, khôngphysicscontact; abort rồiHomekẹt. Giữdata.
- dynamic_run02(V3,bodyR.35,softforecastR.35): FAIL opposing gap<2cm, khôngphysicscontact; bodymargin/softfieldkhôngđủné sớm. Home worldwithin2cm nhưngmapresidual4.48cm>goal4cm, MPPIoutputnearzero. Đềxuất6cmXYtol để tránhchasingnoise; CLIparamset thất bại Node notfound, khôngđược nhận làđãapply. cleanup_v3_note.json ghi rõ. Homecleanup timeout; runner đãcancel/close, hiện không cònrunner.
- dynamic_run03(V4 current): CHƯA chạy bất kỳrobotgoal: startupRPC scene/info timeout trướcaction. Logpreserved, cần tiếp tục test bằngthư mụcMỚI dynamic_run04.

Runtime hiện tại (phải kiểm tra lại PID trướcsignal): docs/smooth_avoidance_20261031/runtime_processes.json: Nav2launchPID89325, guardownedbylaunchPID89340. Các Nav2serversactive; Gazebo/AMCL/EKF/Homevách/RViz vẫn giữ. Dashboard đãđóng tạm, không mở song songtester. Không códynamicmodels theo lầnsceneaudit mới nhất; cần kiểm tra.

Việc ngay tiếp theo:
1. Sửa RPC read-only scene discovery: functions đang kiểm tra C++ CLI gz service scene/info rồi parse protobuf bằnggoogle.protobuf.text_format.Parse (tránhPythontransportdiscovery/GIL). Chỉscene/info được retry/reconnect; KHÔNG blindretrymutation. Input argv, khôngshell interpolation. Worker native smallBooleanrequests có thểgiữ nếuổn.
2. Rerun controlled opposing vớiV4: python3 scripts/test_dynamic_navigation.py --run --person --cases opposing --output-dir docs/smooth_avoidance_20261031/dynamic_run04 >...log. SauPASS chạy python3 docs/smooth_avoidance_20261031/analyze_encounter.py <run>/opposing. BẮT BUỘC passed_while_person_moving=true, gap>=.10m/contact0,goal/Home<15cm. SUCCEEDED hoặcchờngười hếtchạy riêngkhôngđủ.
3. NếuFAIL: xem observed_bodies + audit_map_from_odom soGT và footprint/speed trongtrajectory.csv; khônghạ chuẩn/kết luậnđạt. V4 tăngsoftCspaceR.75/cost245 vàCostCritic6 cầnthửthựctế.
4. Controlled crossing, cóthểbalcony(nếuhẹp khônglọt thìdừnghợplý), static regression trênV4(finaltolerance.06/bodyoverlay). Sauđó tạo lại4crowd bằngCrowdControl rồitest random nếunguồn lựccho phép.
5. Reportso baseline/hạnchế, source snapshot/hashes, CSVtargetactual, plots; runtimeaudit solecmd_velpublishercollision_monitor,1guard,AMCL/EKF,noSLAM,10static/Homeworldmapunchanged. WorldSHA f6f66732e72c0b6b853131f8ee6167d6a92f45063791270a79e32473ffc4f45a.
6. Tạo4người randompaused, mở lại dashboard bằngbash scripts/run_manual_room_test.sh với envđúng, khôngscreenshotdesktop. Kiểm tra actualTkbuttons bằngsend đếninterpreter cówm titleADAM. Capture riêng cửa sổbằng docs/pedestrian_dashboard_20261031/capture_window.py (XComposite),xwininfotìmID; KHÔNGPILdesktopgrab (đãtừngdínhcửa sổprivate).
7. Cậpnhật prompt này và báo ngắn gọn cho user. User yêu cầu lưu promptbàngiao nếuquota gần hết; không thể tự khẳngđịnh quota cònbao nhiêu. Khôngdừng giữa chừng nếu còncông cụ/quota.

Mọi tiếnđộcommentary tiếngViệt <=60s. Hiện chưa được nói đãnéđộngmượt thànhcông; chỉstaticV2đãđạt vànhanhhơn. Nhiệm vụ cònđang thực hiện.
