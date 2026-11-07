"""Independent acceptance report: Gazebo pose after settling, centimetres."""
from pathlib import Path
import json,math,csv,sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parents[1]/'scripts'))
from long_route_metrics import summarize
r=json.loads((root/'run01/result.json').read_text());scene=json.loads((root/'scene/scenario.json').read_text());trace=[json.loads(s) for s in (root/'run01/trajectory.jsonl').read_text().splitlines()]
s=summarize(r,trace,scene)
rows=[q for q in r['checkpoints'] if q['target']['name'] in r['accuracy_acceptance']['checkpoints'] and 'error_world' in q]
old=json.loads((root.parent/'speed_profile_20261030/run01/result.json').read_text());before=next(q for q in old['checkpoints'] if q['target']['name']=='P07_East')
limit=15.;checks=[]
for q in rows:
 t,a=q['target'],q['actual_world'];dx,dy=[100*(a[k]-t[k]) for k in ['x','y']]
 checks.append({'checkpoint':t['name'],'target_x_cm':100*t['x'],'target_y_cm':100*t['y'], 'actual_x_cm':100*a['x'],'actual_y_cm':100*a['y'],'dx_cm':dx,'dy_cm':dy,'yaw_delta_deg':q['error_world']['delta_angle_deg']['yaw'],'passed':math.isfinite(dx) and math.isfinite(dy) and abs(dx)<limit and abs(dy)<limit})
passed=r['status']=='COMPLETED' and len(checks)==3 and all(q['passed'] for q in checks)
output={'verdict':'PASS' if passed else 'CHANGES_REQUIRED','criterion':'abs(dx_cm)<15 AND abs(dy_cm)<15, independently, after settling','p07_trials':checks,'summary':s,'ground_truth_used_for_control':False}
(root/'accuracy_result.json').write_text(json.dumps(output,indent=2)+'\n')
with (root/'p07_comparison.csv').open('w',newline='') as f:
 fields=list(checks[0]) if checks else ['checkpoint'];writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(checks)
fig,ax=plt.subplots(figsize=(7,7),layout='constrained');ax.add_patch(Rectangle((-15,-15),30,30,color='#ccefd1',alpha=.7,label='Acceptance: each axis <15 cm'))
b=before['error_world']['delta_position_cm'];ax.scatter(b['x'],b['y'],c='red',marker='x',s=80,label='Before: P07')
for i,q in enumerate(checks):
 ax.scatter(q['dx_cm'],q['dy_cm'],s=60,label=f"After trial {i+1}");ax.annotate(str(i+1),(q['dx_cm'],q['dy_cm']),xytext=(6,5+8*i),textcoords='offset points')
ax.scatter(0,0,marker='*',c='black',s=90,label='Target');ax.axvline(0,c='gray',lw=.7);ax.axhline(0,c='gray',lw=.7);ax.set(xlim=(-45,45),ylim=(-45,45),xlabel='Actual - target X (cm)',ylabel='Actual - target Y (cm)',title='P07 independent Gazebo error');ax.set_aspect('equal');ax.grid(alpha=.2);ax.legend(loc='upper left',fontsize=8);fig.savefig(root/'p07_accuracy.png',dpi=150);plt.close(fig)
report=[output['verdict'],'','# P07: kiểm soát sai số từng trục — 30/10/2026','',
 'Tiêu chí người dùng: **|ΔX| < 15 cm và |ΔY| < 15 cm**, không thay bằng ngưỡng khoảng cách XY. Δ=thực tế−mục tiêu. Đích cố định (1103,50; 0,00; 0,00) cm, yaw 90°. Pose thực tế là model origin adam_robot trong Gazebo world, mục tiêu map hình học căn cùng world. Đo sau khi đứng yên.','',
 f"Trước sửa: ΔX={b['x']:+.2f} cm, ΔY={b['y']:+.2f} cm. Sau sửa:",'',
 '| Lượt | X mục tiêu (cm) | Y mục tiêu (cm) | X thực tế (cm) | Y thực tế (cm) | ΔX (cm) | ΔY (cm) | Kết quả |','|---|---:|---:|---:|---:|---:|---:|---|']
for i,q in enumerate(checks):report.append(f"| {i+1} | {q['target_x_cm']:.2f} | {q['target_y_cm']:.2f} | {q['actual_x_cm']:.2f} | {q['actual_y_cm']:.2f} | {q['dx_cm']:+.2f} | {q['dy_cm']:+.2f} | {'PASS' if q['passed'] else 'CHANGES_REQUIRED'} |")
report+=['','## Thay đổi và bằng chứng','',
 'Baseline đối chiếu /amcl_pose theo timestamp scan với pose vật lý nội suy: tại P07 sai lệch định vị Y khoảng +29,30 cm, covariance Y .2689 m². Odometry EKF căn theo mẫu đầu để audit lệch Y khoảng +1,56 cm ở mẫu gần P07; sai số XY lớn nhất trên toàn lượt cũ khoảng 3,99 cm. Xem baseline_diagnosis.json; đây là phân tích offline, không đưa Gazebo vào điều khiển.',
 'Giảm alpha1..4 AMCL từ .2 xuống .001 riêng cho cấu hình mô phỏng wheel/IMU đã đo. Dung sai dừng XY .10 → .04 m, yaw .035 → .025 rad; goal checker và RPP stateful=false để kiểm tra lại XY khi xoay đích. Giữ nguyên tốc độ đường thẳng tối đa .60 m/s, world/map/8 hộp và mọi tọa độ mục tiêu. Không cộng bù theo lỗi cũ, không teleport, không reset pose theo Gazebo trong quá trình chạy.',
 'Công thức nhiễu lấy mẫu chuyển động được đối chiếu [Nav2 Jazzy](https://api.nav2.org/nav2-jazzy/html/differential__motion__model_8cpp_source.html). Việc RPP kiểm tra lại XY đối chiếu [mã RPP Jazzy](https://api.nav2.org/nav2-jazzy/html/regulated__pure__pursuit__controller_8cpp_source.html). Không áp dụng các alpha này cho phần cứng khi chưa đo nhiễu riêng.','',
 '## Kiểm tra','',f"Trạng thái bài đo: {r['status']}; hoàn thành {s['completed_checkpoints']}/{s['planned_checkpoints']} đích. Tuyến {s['travel_distance_m']:.2f} m, {s.get('mission_duration_sim_s',0):.2f} giây mô phỏng. Một vòng đủ Bắc→Tây→Nam→Đông→Home, sau đó hai lần SE→P07, cuối cùng về Home. Tham số giữ nguyên toàn bài. Ground truth chỉ ghi/audit/đánh giá, không tạo feedback dẫn đường. Script tự báo CHANGES_REQUIRED nếu bất kỳ phép đo P07 nào vượt giới hạn; không suy từ SUCCEEDED của Nav2 sang PASS vật lý.",
 'Build/CTest adam_bringup PASS; syntax script thử PASS; runtime_parameters.json xác nhận giá trị thực. Giới hạn áp dụng kết quả đã đo của ba lần trong mô phỏng này, chưa chứng minh mọi điều kiện hoặc robot thật.']
if r.get('home_error_against_target'):
 h=r['home_error_against_target'];report+=['',f"Robot đã dừng tại Home: ΔX={h['delta_position_cm']['x']:+.2f} cm; ΔY={h['delta_position_cm']['y']:+.2f} cm; Δyaw={h['delta_angle_deg']['yaw']:+.2f}°. Không hiệu chỉnh sau phép đo."]
report+=['','## Dữ liệu','', '[So sánh P07 CSV](p07_comparison.csv), [kết quả tiêu chí JSON](accuracy_result.json), [đồ thị sai số](p07_accuracy.png).', '[Mọi đích và tọa độ thực tế CSV](run01/checkpoint_errors.csv), [kết quả gốc](run01/result.json), [context](CONTEXT.md), [tham số runtime](runtime_parameters.json).', 'Dữ liệu gốc: run01/rosbag (scan/TF/odom/AMCL/IMU/costmap/cmd_vel), run01/trajectory.jsonl (pose Gazebo/time), run01/events.jsonl, run01/controls.jsonl. Baseline cũ giữ tại docs/speed_profile_20261030/run01/.']
(root/'REPORT.md').write_text('\n'.join(report)+'\n');print(json.dumps(output,indent=2))
