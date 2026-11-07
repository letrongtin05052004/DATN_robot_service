from pathlib import Path
import json,csv,io,hashlib,shutil
ROOT=Path(__file__).resolve().parents[2];DOC=Path(__file__).resolve().parent
nav=json.loads((DOC/'nav_run02/report.json').read_text());assert nav['status']=='PASS';probe=json.loads((DOC/'crowd_probe.json').read_text());geo=json.loads((DOC/'geometric_clearance.json').read_text())
cols=['destination_id','destination','nav2_status','target_x_cm','actual_x_cm','dx_cm','target_y_cm','actual_y_cm','dy_cm','target_z_cm','actual_z_cm','dz_cm','target_yaw_deg','actual_yaw_deg','yaw_error_deg','xy_cm','recoveries']
s=io.StringIO();w=csv.DictWriter(s,fieldnames=cols);w.writeheader();w.writerows({k:r[k] for k in cols} for r in nav['goals']);(DOC/'target_actual.csv').write_text(s.getvalue())
rows='\n'.join('| '+' | '.join([r['destination'],*[f'{r[k]:+.2f}' for k in ['target_x_cm','actual_x_cm','dx_cm','target_y_cm','actual_y_cm','dy_cm','yaw_error_deg']],str(r['recoveries'])])+' |' for r in nav['goals'])
text=f'''# Nhóm người đi bộ ngẫu nhiên — triển khai và kiểm thử

Đã thay điều khiển một người theo vòng cố định bằng nhóm1–6người (mặc định4) trên dashboard. Các người có áo màu khác nhau. Nút Tạo nhóm/Cho nhóm đi bộ/Tạm dừng nhóm/Gỡ nhóm và Đổi ngẫu nhiên. Tạo/đổi nhóm chỉ khi ADAM đã dừng và kết thúc/hủy hành trình; nhóm mới luôn tạm dừng. Giữ điều khiển phòng/Home và ghi sai số.

Mỗi người dùng PRNG seed riêng, tự chọn đích mới **ở runtime**, A* trên grid vùng hành lang đo từ world và10fixture hiện tại, làm gọn đường bằng kiểm tra đoạn nhìn thẳng. Tốc độ đích ngẫu nhiên0,25–0,50m/s, tăng tốc0,45m/s², giảm khi cua; dừng0,5–3giây ở đích. Khi chặn lâu4–8giây, tự chọn/tìm lại đường. Không có danh sách điểm tuần hoàn định trước. Người chỉ đi trong phần hành lang có đường thông, tránh tường/vật tĩnh, nhường người khác và ADAM. Các vật tĩnh đang chặn nhánh được giữ nguyên, không xóa để làm phép thử dễ hơn.

Plugin **WanderV6/libadam_dynamic_wander_v6.so** là thư viện riêng, giữ PersonV5/MotionV2 để tái lập thử cũ. Gait theo quãng đường, pause đóng băng vị trí và động tác; colliderR0,25m,cao1,74m. Seed và grid lưu crowd_latest.json/crowd_<timestamp>.json. Dữ liệu world NPC dùng cho **hành vi người và audit**; guard/MPPI của ADAM vẫn chỉ nhận LiDAR/TF/odom/costmap. Không publish cmd_vel trực tiếp, không bù định vị hoặc teleport ADAM.

## Kiểm tra nhóm

`crowd_probe.json`:4người, seed3103101, **{probe['sim_duration_s']:.2f}giây mô phỏng**, mỗi người di chuyển {min(v['travel_m'] for v in probe['people'].values()):.2f}–{max(v['travel_m'] for v in probe['people'].values()):.2f}m, đã có nhiều lần chọn lại đích. Pause/resume qua cùng worker của dashboard đạt, không tăng elapsed hoặc đổi pose khi dừng. Contact robot0.

`geometric_clearance.json`: kiểm tra độc lập thân tròn người với collision tường/10fixture và nội suy các cặp người về cùng sim stamp. Hở tường/vật tĩnh nhỏ nhất **{min(geo['minimum_wall_or_static_gap_m'].values())*100:.2f}cm**, hở giữa hai người nhỏ nhất **{min(geo['minimum_people_surface_gap_m'].values())*100:.2f}cm** trong đoạn probe. Không chỉ dựa contact physics0 vì collision giữa hai model static có thể không được physics phát contact.

## Lượt điều hướng cuối

`nav_run02`: Home setup → X03.02A → PTN Đo lường → Home,4người ngẫu nhiên cùng hoạt động. **PASS**, đủ3đích yêu cầu, Nav2 SUCCEEDED và |ΔX|,|ΔY|<15cm ở mỗi đích. Hở footprint bảo thủ ADAM0,54×0,52m với thân ngườiR0,25 nhỏ nhất **{nav['min_clearance_m']*100:.2f}cm**, robot contact với người0. Tất cả mô hình cố định gồm HOME ROBOT giữ nguyên trước/sau lượt.

Đã có gặp người ngược chiều trong hành lang Đông: ADAM nhường, người đổi đường và robot tiếp tục tới phòng. Đây là nhiều người chạy đồng thời trên map; lượt này chưa kiểm chứng nhiều người đồng loạt cắt sát quanh robot.

Tọa độ và sai lệch **cm**, yaw **độ**, Δ=thực tế−đặt, số chốt từ Gazebo sau khi đứng yên. Mọi Z đặt0, Z thực khoảng−2,10×10⁻⁷cm (sai số số học mô phỏng); CSV gốc giữ nguyên số đầy đủ.

| Đích | X đặt | X thực | ΔX | Y đặt | Y thực | ΔY | Δyaw ° | Recovery |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{rows}

Dữ liệu đối chiếu `target_actual.csv`; toàn bộ session: `{nav['session']}`. Mỗi người có thư mục trajectory.csv, planned_paths.json, speed_guard_states.json và metrics.json. Đo khoảng hở dùng robot pose nội suy về stamp người; không lấy khoảng cách từ marker odom làm sai số.

## Lượt chưa đạt và sửa

`nav_run01` FAIL: robot dừng tạiX≈−3,02m, dù người gần nhất còn vài mét; guard dự báo đường người có thể quét qua robot trong20giây đã ra gần-dừng quá sớm. Sau20giây không tiến triển, dashboard hủy goal và tựHome. Runner cũ chờ kết thúcHome50giây thực quá ngắn khi mô phỏng chậm, đã hủyHome; Audit.save cũng lỗi khi mẫu trướcgoal có goal_distance=None. Raw CSV/events/log lỗi giữ nguyên; worker idle được kết thúc sau khi xác nhận robot đứng yên.

Đã sửa: vật đang tới từ xa chỉ giảm xuống0,30m/s; gần-dừng0,001m/s khi khoảng cách<2,5m và thời gian tiếp cận<8giây. Các cơ chế scan/costmap/collisionmonitor vẫn bật. Cập nhật test cho vật xa và gần. Runner chờ tựHome tối đa300giây thực, xử lý mẫu chưa cógoal, luôn kết thúc/ghi lỗi khi metrics lỗi. Lượt02 tự đi vềHome setup bằng Nav2 rồi chạy cấu hình giữ nguyên trong toàn lượt, không reset robot pose.

## Verification và giới hạn

Build adam_dynamic_obstacles/adam_bringup PASS; CTest ba package PASS. Unit C++ kiểm tra grid/path/không cắt tường/chặn người/replay và đích thay đổi. Python random crowd7casePASS, dynamic13casePASS, dashboard10casePASS, manual31casePASS. `widget_test.json` kiểm tra widget số người, pause/resume/randomize và nútHome độc lập; kiểm tra nút thật phiên đang mở ghi riêng live_button_test.json. Nguồn ghi SHA256 trong source_manifest.json.

Còn hạn chế: PTN Đo lường cần{next(r['recoveries'] for r in nav['goals'] if r['destination_id']=='ptn_do_luong')}recovery và chờ; chưa tối ưu độ mượt. Đây là hành vi chọn mục tiêu ngẫu nhiên/nhường cơ bản, chưa là social navigation đã hiệu chỉnh theo người thật. Đã chạy chuyển động/điều hướng với4người, chưa xác nhận mọi seed,6người di chuyển, nhiều người cắt ngang đồng thời hoặc tốc độ người nhanh hơn0,50m/s. Grid dùng world/10manifest hiện tại; chưa tự cập nhật vật tĩnh người dùng di chuyển tay trong Gazebo. Chưa chạy phần cứng.

Hướng dẫn vận hành: HUONG_DAN.md. Sau kiểm thử robot tạiHome, nhóm tạm dừng để người dùng tự bật; không mở thêm Gazebo/Nav2 trùng domain74/partition adam_manual_validation_20261031.
'''
(DOC/'REPORT.md').write_text(text)
files=['scripts/crowd_scenarios.py','scripts/crowd_dashboard.py','scripts/dynamic_speed_guard.py','scripts/manual_room_test.py','scripts/dynamic_scenarios.py','scripts/test_random_crowd_navigation.py','scripts/test_dynamic_navigation.py','src/adam_dynamic_obstacles/src/wander.cpp','src/adam_dynamic_obstacles/include/adam_dynamic_obstacles/wander_grid.hpp','src/adam_dynamic_obstacles/test/test_wander_grid.cpp','src/adam_dynamic_obstacles/CMakeLists.txt','src/adam_bringup/CMakeLists.txt','src/adam_bringup/package.xml','tests/check_dynamic_scenarios.py','tests/check_random_crowd.py']
manifest=[]
for f in files:
 source=ROOT/f;dest=DOC/'source_snapshot'/f;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,dest);manifest.append({'path':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest()})
(DOC/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Report/CSV/source snapshot saved')
