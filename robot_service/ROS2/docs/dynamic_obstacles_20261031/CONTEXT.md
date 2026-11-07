# Technical Context Brief - vật cản động ADAM

- ROS2 Jazzy / Gazebo Harmonic gz-sim8, gz-transport13, gz-msgs10 dev có sẵn. Phiên domain 74, partition adam_manual_validation_20261031. World iuh_x03_realistic giữ nguyên; 10 khối tĩnh giữ nguyên gồm khối trước X03.03 ở Tây và R09 ban công.
- Nav2: Smac2D replan 1Hz, RPP mở rộng centering/speed caps <=0,6m/s, local scan obstacle/collision checking, collision_monitor approach TTC 1,2s. Dashboard có stall >0,20m /20s tự Home, Home thành công tự clear local/global và chờ scan/full grids mới. Không chạy SLAM cùng AMCL.
- Script dynamic cũ giả định model/world cũ; gọi CLI set_pose mỗi bước không phù hợp làm bằng chứng chuyển động liên tục. Script nav obstacle cũ đặt AMCL về (0,0), không dùng trong map hiện tại.
- Kiến trúc: package adam_dynamic_obstacles chứa Gazebo System plugin gắn đúng model proxy; SetWorldPoseCmd trong PreUpdate theo simTime, không publish cmd_vel. Model static collision được dịch chuyển có kịch bản, không phải người/xe có điều khiển phản ứng. Telemetry lấy worldPose sau physics, liên tục 20Hz. Contact sensor đọc ContactSensorData của riêng link nếu hỗ trợ.
- Đường đi proxy được kiểm tra theo mặt vách SDF, tránh các khối tĩnh. Hỗ trợ pause/resume, finite hoặc vòng kín không nhảy đầu-cuối. GUI/SLAM/URDF/map không bị thay. Gazebo model được thêm runtime bằng đường dẫn plugin tuyệt đối; có thể gỡ riêng.
- Test: ngang Bắc, ngược chiều Bắc, tạm chặn ban công rồi nhường. Mọi chuyển động robot dùng Backend/Nav2; ground truth chỉ để audit và kích hoạt thời điểm kịch bản, không làm feedback lái/định vị. Ghi scan/costmap/TF/command/path/GT/proxy, clearance footprint bảo thủ và contact nếu có, sai số goal/Home, trạng thái Home-reset, trạng thái auto Home.
- Giữ mọi ca lỗi; không kết luận không va chạm chỉ từ SUCCEEDED. Kết thúc gỡ model thử, mở dashboard lại, có demo chuyển động được kiểm tra riêng để người dùng test. Nêu rõ giới hạn reactive avoidance, không tuyên bố dự đoán chuyển động người.

## Cập nhật sau các ca lỗi

- Giữ nguyên RPP FollowPath; thêm DynamicAvoidance MPPI và ControllerSelector cho dashboard BT. dynamic_speed_guard theo cụm scan trong odom, dự báo vận tốc hằng <=2,5s, cap SpeedLimit .08/.30 m/s và chọn MPPI khi có vật chuyển động trước mặt. Không dùng GT trong controller/guard.
- PredictionLayer riêng trong local/global trước inflation, subscribe /dynamic_obstacle_predictions, TTL0,6s; chỉ thêm vùng dự báo, không sửa/xóa raw obstacle_layer. Ý tưởng xóa các dấu cũ theo trail đã bỏ trước khi chạy live, không bật.
- AMCL likelihood_field_prob, do_beamskip=true, max_beams120 để giảm ảnh hưởng vật mới lên định vị; set runtime thành công. Sai số GT vẫn báo độc lập, không bù.
- Đã thay riêng navigation stack đang chạy, giữ Gazebo/AMCL/EKF và 10 fixtures. Pid hiện tại docs/.../v3_processes.json; main centered_navigation cũ vẫn quản lý thế giới/localization, nav hiện là launch mapping_navigation riêng. Guard ngoài launch pid v3. Khi restart toàn mô phỏng centered_navigation sẽ tự chạy guard mới.
- MotionV2 trong library v3 để tránh loader của Gazebo cache .so cũ. ContactSensorData đặt trên collision body trực tiếp, đọc mỗi physics-step và đếm contact robot theo ancestor entity id. Proxy tĩnh được dịch chuyển bằng SetWorldPoseCmd: không phải physical pedestrian có avoidance.
- Lượt run01: crossingFAIL khoảng hở âm. run02 crossing clearance0,329m nhưng đích X lệch17,67cm (accuracyFAIL dù avoidPASS cũ). run03 opposingFAIL và balcony timeout/detour, giữ dữ liệu. run04 prediction+RPP opposing vẫnFAIL. run05 plugin cache tên cũ không chạy -> infrastructureFAIL. run06 đang kiểm tra MPPI và proxy v3.
- Tests tới hiện tại: controller CTest/gtests16, dynamic6, bringup4 PASS. Test layer xác nhận forecast hết hạn/empty không xóa fixture quan sát độc lập. Cần chạy lại sau thay đổi cuối và đưa báo cáo đúng tránh gọi tất cảPASS khi accuracy hoặc clearance chưa đạt.

## Tiếp tục 12:19 - trạng thái cần giữ

- v5_processes.json là PID nav/guard hiện hành; guard được restart nhiều lần, file giữ pid mới nhất (37980 tại cập nhật này). Nav launchmapping riêng pid35016 vẫn đang chạy; Gazebo/AMCL/EKF cũ giữ nguyên. Dashboard tạm đóng cho test; phải mở lại cuối, không khởi động thế giới mới.
- run07 lặp MPPI cũ phát hiện PHYSICS CONTACT thật, đã dừng test, gỡ proxy và về Home. Node rclpy SIGINT tự shutdown khiến cleanup cũ treo; đã xác nhận action terminal + proxy gỡ, dừng đúng pidtest33070. Run07 mất metrics nhưng log có contactcumulative, robottrace giữ; không dùng như PASS.
- Bộ test hiện fail-fast khi contact>0 hoặc geometric gap<2cm; signal_handler_options=NO để cancel qua Backend trước shutdown. Không publish cmd_vel.
- run08: earlyyield .001 m/s tránh contact nhưng stall20 tựHome -> nhiệm vụ chưa đạt. Home cuối thànhcông. Nguồn jitter là wall-fragment centroid làm track giả.
- dynamic_speed_guard hiện fitcircle radius0.12..0.40m cho cụmcurved, residual<0.025; không theo dõi box/cart thẳng bằng predictor, rawObstacleLayer vẫn thấy tất cả. Đây là phạm vi prototype người/cylinder, phải báo giới hạn.
- Own object line sweeps current robot pose within .65m, range5m -> SpeedLimit .001 (Nav2 0 là khônggiớihạn), giữ ngay cảego đứngyên. Crossing .08, tiếp cậnkhác .30, cruise .60. Forecast disk đườngkính1.1m, horizon2.5s, TTL.6s, carve hiệnrobot.38m. Không sửa raw obstacle layer.
- MPPI chọn khi movingtrack trước mặt, giữ4s; feedbackNav2 distance_remaining<.8m buộcRPP để căn góc. AMCL beamskip bật, guard fitcylinder giảm nhậnnhầm vậtchuyểnđộng.
- BT đã thêm PathLongerOnApproach prox5m lengthfactor2 -> CancelControl/Wait8s nếu đường gầnđích dàiđộtngột, sauđó tínhlại; recoveryWait1s giữ stallwatch20 độc lập. always_reload_bt_xml=true đãsetruntime.
- Proxy plugin hiện MotionV2 trong libadam_dynamic_motion_v3.so, collision ContactSensorData trực tiếp trên Collision, cumulative step có contact thật. V3 đãtelemetrycontactavailable=1. Không sửa lại libraryfilename đangloaded; nếu sửa C++plugin phải tênfile mới hoặc restartGazebo (tránh restartworldđanggiữfixtures).
- scenario balcony đổi thành: x8,y-14.4 giữ2s -> y-14 sau1.2s -> giữ3s -> nhườngvề-14.4 sau1.2s, tổng7.4s. Đích x6.9 y-14, xuấtphát x10.2 y-14 quaNav2. Old run03 đã timeout vì detour trước khi nhường, vẫn giữ.
- run09 hiện đang chạy opposing/crossing/balcony với bộlọcfitcircle mới; logrun09.log và dữ liệu run09/. Cần xem kếtquả, tiếp tụcfix nếu thiếu và báo đúngfailure.
- TestsPython dynamic10 PASS; manual31 PASS. CTest gần nhất allPASS controller16, dynamic6,bringup4 (đây cóđếmtrùnggtest report, nên báo lệnh/checkPASS thayvì tổng26).

## Cập nhật 12:27

- run09 đã kết thúc, static_scene_unchanged=true. Opposing/crossing FAIL theo fail-fast margin, không claimPASS. Balcony SUCCEEDED, no physicscontact, min conservative gap0.059m (<thiếtkế0.10), goalerrors X7.98cm Y3.43cm yaw-0.55deg. Homecuối xemreportJSON.
- Rootcause quan trọng: dùng TF exact trong scan callback trước khi EKF transform tới làm drop nhiều frame. Guard đã có pendingdeque + timer chờ TF tối đa0.35sim s; đo thực tế moving route 231/231 frame xử lý, expired0. Chỉ dự báo/giới hạn khi có dữ liệu mới; layerTTL giữfailclosed.
- Guard filterstaticstructures từ /map (ROS staticmap + map/odom TF, khôngGT) quanhcirclecandidate0.22m để bỏ wall-corner tracks. Fitcurved3point + knownradius0.22 fallback cho flatfacet GPU cylinder, giới hạn residual0.025m. Retainmissedtrack0.4s tránh resetage mỗikhimất1frame.
- Halo giữ6sim s khi confirmedmovingtrack đã dừng; nếu cònmovingforecast thìdiameter1.1m, nếu chỉstoppedhalo thìdiameter0.8m. HếtTTL/track sẽxóa riêngprediction, rawscanmarking vẫn giữ.
- Current nav processes docs/.../v5_processes.json: nav35016, guard46304 (guard_v10.log). Phải dùng file PID thay vì hardcode sau các restart.
- run10 đang chạy cả3ca với toàn bộ fix mới. Log run10.log. Audit mới nội suy robotXY/yaw về đúng stamp proxy20Hz, córobot_interpolation_bracket_s; lưu scan_tf_processing_fraction từ guardcounters. PASS yêu cầu >=80% khungscan xửlý, no physicscontact, minpadfootprintgap>=0.10m, Nav2SUCCEEDED và |dx|,|dy|<15cm. Giữ tất cảfailures cũ.
- Cần chờ run10, nếupass lặp ít nhất opposing/crossing để kiểmtraổnđịnh (đã từng fail ngẫunhiên). Build/checks saufixcuối, báo cáoCSV/plots vàmởlạidashboard. Không đểbậtloopuntested; có thểđặtproxy paused cho ngườidùng. dynamic_obstacle_demo.py có --paused, wrapper scripts/run_dynamic_obstacle_demo.sh tự tìmphiên đangchạy.

## Cập nhật 12:45 - cấu hình cuối đạt ba đích, đang về Home

- Runtime cuối là mapping_navigation.launch.py pid56221, sở hữu luôn guard pid56236; file runtime_processes.json. Guard đã chuyển từ centered_navigation vào mapping_navigation để không thiếu khi launch nav riêng. Old v5_processes.json KHÔNG CÒN ĐÚNG, đừng dùng.
- run10 hoàn tất: Bắc opposingPASS min16,46cm, crossingPASS41,95cm; balconygoalSUCCEEDED nhưngmargin6,15cm ->FAIL theo ngưỡng10cm. Giữ baseline này.
- run11 dùng source_snapshot/source_manifest.json hiệnđãlưu. Cấu hình halo cuối: nếu còn scan quan sát thân từng chuyểnđộng, duytrìextra8cm (cloud diameter0.60m); khi đangmoving forecastdiam1.10m. Track body ở sátwall có thểmerged vàowallcluster: retain track bằng>=3rawreturns trênvisiblecircle, đãlọcđiểmstructuralmap, không dùngGT. Nếu khôngcònquan sát thìtrackmất0.4s +TTL0.6s. Không giữblind6giây nhưrun10.
- run11 opposingPASS min19,80699cm, contact0, scanprocessing100%, ΔX/ΔY<15cm vàHomeSUCCEEDED. crossingPASS42,897cm, contact0, scan100%, goalX+3,166cm Y-0,340cm yaw+0,0467°, HomeSUCCEEDED.
- run11 balconyđíchSUCCEEDED (testid8), min12,0319cm, contact0, scan100%, goalX+6,15486cm Y+4,08752cm yaw+0,66780°, 5recoveries vàstationary_near_obstacle15,05simsec. ĐangHome sauđó, cầnchờxong mớiallPASS.
- Bancony vẫn chậm (goal44,5simsec chođoạn3,3m), có lúcguard nhậntrackgiảtừstaticunmappedbox (vídụvx-.75 trongguardprobe); hiện xử lý bảo thủ nêndừngnhườngchứkhôngvachạm. PHẢI nêu limitation hiệuquả/mượt, khôngclaim tracking mọihình/tốcđộ. Không thêmfixgiữarun11 để giữnguyênsosánh.
- test_dynamic_navigation hiện nội suyGTrobot vềstamp proxy, maxbracket<0.10s; failfast contact hoặcgap<2cm. PASSngoàigoal&margin cònscanprocessing>=80%, |dx|,|dy|<15cm vàHomeaccuracy. SignalhandlerNO giúpCtrlCcleanupquaNav2 trướcROSshutdown.
- Chạy summarize.py sau khi run11 report.json cóđủ3case đểtạoREPORT.md,summary.csv,final_summary.json,dynamic_results.png. Script cóbảngso sánhrun10/11, final_all_pass chỉtínhrun11, khôngxóa baselinefail. Cầnchỉnhproseunitspacesvàgiớihạnca bancony trongREPORTnếucần.
- Việc còn lại: chờrun11Home; kiểmtratrajectoryplots bằngview_image; chạyprepare_demo.py để verify pause/resume +1loop vàđểmodel xanhpausedgầnBắc; mởlạidashboard (screenshot KHÔNG dùng vìImageGrab đãchụpnhầmprivatewindowởtasktrước); copy3manifesttĩnh+demo vào thưmụcphiênmới, cậpnhậtdashboard_session.txt củaauto_home/home_costmap docs. CóHUONG_DAN.md mới choresume/pause/removeCLI.
- BuildfinalPASS, CTest bringup4/dynamic6/controller16 đềuPASS (sốsummary cóđếmtrùnggtest; chỉbáolệnhPASS), Python dynamic12/manual31PASS. Sourceworld/map chưa sửa.
