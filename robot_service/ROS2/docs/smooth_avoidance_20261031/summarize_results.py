"""Regenerate measured result tables. Unfinished runs are omitted, never PASS."""
import csv,json
from pathlib import Path
P=Path(__file__).resolve().parent
rows=[];encounters=[]
for name,version,segment in [
    ('dynamic_run08','V8','original'),
    ('dynamic_run09','V8','original'),
    ('dynamic_run11','V9','recovered'),
    ('dynamic_run12','V9','recovered'),
    ('dynamic_run15','V9','recovered'),
    ('dynamic_run16','V9','recovered'),
]:
 f=P/name/'report.json'
 if not f.exists():continue
 d=json.loads(f.read_text())
 for c in d['cases']:
  m=c.get('metrics',{});r={'run':name,'version':version,'localization_segment':segment,'case':c['case'],'status':c.get('status'),'all_pass':d.get('all_pass'),'human_gap_cm':100*m['min_conservative_footprint_clearance_m'] if m.get('min_conservative_footprint_clearance_m') is not None else None,'stop_sim_s':m.get('stationary_near_obstacle_sim_s'),'robot_contact_steps':m.get('robot_contact_steps'),'scan_tf_processing_fraction':m.get('scan_tf_processing_fraction')}
  for filename,key in [('active_avoidance.json','active_avoidance'),('static_clearance.json','static_clearance')]:
   a=P/name/c['case']/filename
   if a.exists():r[key]=json.loads(a.read_text())
  encounters.append(r)
  for phase in ['goal','home']:
   if phase in c:rows.append({'run':name,'version':version,'localization_segment':segment,'phase':phase,**c[phase]})
for name in ['static_run04','static_run05','crowd_run01']:
 f=P/name/'report.json'
 if not f.exists():continue
 d=json.loads(f.read_text())
 for goal in d.get('goals',[]):rows.append({'run':name,'version':'V9','localization_segment':'recovered','phase':'goal',**goal})
columns=['run','version','localization_segment','phase','destination_id','nav2_status','measurement_valid','target_x_cm','actual_x_cm','dx_cm','target_y_cm','actual_y_cm','dy_cm','target_z_cm','actual_z_cm','dz_cm','target_yaw_deg','actual_yaw_deg','yaw_error_deg','xy_cm','axis_15_pass','recoveries','started_sim_s','measured_sim_s']
with (P/'target_actual.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(rows)
(P/'encounter_summary.json').write_text(json.dumps(encounters,indent=2)+'\n')
lines=['# Giá trị đặt và thực tế','', 'X/Y/Z và sai lệch dùng cm; yaw dùng độ. Δ = thực tế Gazebo sau đứng yên − giá trị đặt; Δyaw chuẩn hóa ±180°. Z mốc0 ở base_footprint trên sàn. Không dùng map/odom ước lượng làm số thực tế.','', '| Lượt | Đích | X đặt / thực / Δ (cm) | Y đặt / thực / Δ (cm) | Yaw đặt / thực / Δ (°) | Nav2 |','|---|---|---|---|---|---|']
for r in rows:
 values=[]
 for a,b,c in [('target_x_cm','actual_x_cm','dx_cm'),('target_y_cm','actual_y_cm','dy_cm'),('target_yaw_deg','actual_yaw_deg','yaw_error_deg')]:values.append(f"{r[a]:.2f} / {r[b]:.2f} / {r[c]:+.2f}")
 lines.append('| '+' | '.join([r['run'],r['destination_id'],*values,r['nav2_status']])+' |')
lines+=['','Lưu ý: run08–09 và run11 trở đi khác phiên định vị do các ROS nodes nền mất trước run10. Run10 không có robot action; AMCL/EKF được khởi tạo lại với Home prior cấu hình, không dùng ground truth. Không coi chênh lệch giữa hai phiên là phép A/B thuần controller. Các giá trị Z rất gần0 vẫn có trong CSV gốc.','']
(P/'TARGET_ACTUAL.md').write_text('\n'.join(lines))
print('Measured goals:',len(rows),'controlled encounters:',len(encounters))
