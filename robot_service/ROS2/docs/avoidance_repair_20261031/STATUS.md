# Trạng thái kiểm chứng

CHANGES_REQUIRED — chưa chốt mục tiêu né động.

Giữ nguyên Home(8,10.5,0),yaw180°,world/map/tỉlệ/10fixtures. Smac2D,MPPI/RotationShim,AMCL/EKF và collisionmonitor/smoother giữ nguyên. Mã mới: hết hạn track giả bị tường/hộp gia hạn; lọc mặt hộp; chọn bên né theo khoảng trống costmap; tách têncontrolledmodeltheolượt; RPCnativecreate/remove và scene reconciliation sau mấtACK; confirmngườiACTIVE trước gửirobotgoal. Không giảmfootprint/collisionmargin,khôngcmd_veltrựctiếp.

Đã chạy: dynamic22unitPASS;3packages38testsPASS;static01out+HomePASS0recovery. Đi meanmoving.500m/s,gap32.97cm,dx−1.06cm,dy−.52cm;vềmeanmoving.527m/s,gap33.18cm,dx+2.39cm,dy+4.58cm,yaw−.62°. Dừngxađích3.95s ởlượtHomebao gồmxoayđầu. Không tuyên bố mọiđoạnđều.5m/s.

Home từvịtríkẹt banđầuSUCCEEDED0recovery,dx−5.76cm,dy+3.11cm,yaw−.83°. SauhủyencounterHomeSUCCEEDEDdx−7.37cm,dy+.89cm,yaw−1.03°.

Opposing04 (trước free-sidecritic) FAIL gap.216cm,contact0,safetyabort. Không lấy0contact làm đạt. Opposing01/02/03/05/06vướngreadiness/create/enable/sceneRPC;giữlogs. Free-sidecritic đãbuild/CTestPASSnhưngCHƯAcóencounterPASS. Opposing07đang/chờchạy;kiểmtraprocess/logthựctếtrướckếtiếp.

Cácnhómngườiđãgỡtạm,dashboardđóng;RViz/inputs/Nav2mới runtime.json. Khôngteleportrobot;usercho trợlýtựkhôiphụcinitialpose1lần,dùngstationaryGazeboseedvàghirõinitial_pose_recovery.json. KhôngdùngGTchođiềukhiểnsaukhôiphục. Đây là segmentAMCL/EKFmới.

Cần tiếp: xácminhguardheartbeat/dịchvụGazebostable;opposingfree-sidePASSvàactivecrossover;crossing/dangerintrusion/disappearance+Home;staticregressionfinal;nhiềungườithựcsựgặpnhau;dashboardrestore. Khôngkếtluậntoànbộđạtchỉtừbáocáocũ17:51.
