"""Audit room identity, door-facing ray and independent physical arrival error."""
import csv,json,math,re
from pathlib import Path
import yaml
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parent;ROS=ROOT.parents[1]
registry=yaml.safe_load((ROS/'src/adam_bringup/config/iuh_x03_waypoints.yaml').read_text());r=json.loads((ROOT/'run01/result.json').read_text());rows=[]
for q in r['checkpoints']:
 if not q['target'].get('door_link') or 'actual_world' not in q:continue
 target=q['target'];key=target['room_id'];which=target['entrance'];base=registry['waypoints'][key];entry=base if which=='primary' else base['alternate_entrances'][which]
 assert target['door_link']==entry['door_link'];assert target['x']==entry['pose'][0] and target['y']==entry['pose'][1]
 pose=q['actual_world'];angle=entry['pose'][2];u=(math.cos(angle),math.sin(angle));t=(-u[1],u[0]);sx,sy,_=entry['sign_center_world'];delta=(sx-pose['x'],sy-pose['y']);distance=sum(v*w for v,w in zip(delta,u));normal_dot=math.cos(pose['yaw']-angle)
 ray=distance/normal_dot if normal_dot>0 else -1.;vx,vy=math.cos(pose['yaw']),math.sin(pose['yaw'])
 projected=(pose['x']+ray*vx-sx)*t[0]+(pose['y']+ray*vy-sy)*t[1]
 ray_hit=ray>0 and abs(projected)<=entry['door_width_m']/2
 lateral=-(delta[0]*t[0]+delta[1]*t[1]);e=q['error_world'];dx,dy=e['delta_position_cm']['x'],e['delta_position_cm']['y'];yaw=e['delta_angle_deg']['yaw']
 accuracy=all(math.isfinite(z) and abs(z)<15 for z in [dx,dy]);facing=abs(yaw)<5
 row={'room_id':key,'room_name':base['name'],'entrance':which,'door_link':entry['door_link'],'sign_texture':entry['sign_texture'],
  'target_x_cm':100*target['x'],'target_y_cm':100*target['y'],'target_yaw_deg':math.degrees(angle)%360,
  'actual_x_cm':100*pose['x'],'actual_y_cm':100*pose['y'],'actual_yaw_deg':math.degrees(pose['yaw'])%360,
  'dx_cm':dx,'dy_cm':dy,'xy_cm':e['distance_xy_cm'],'yaw_error_deg':yaw,'door_lateral_cm':100*lateral,
  'distance_to_sign_plane_cm':100*distance,'facing_ray_door_offset_cm':100*projected,'ray_hits_assigned_door':ray_hit,
  'axis_15_pass':accuracy,'facing_5deg_pass':facing,'passed':q['success'] and accuracy and facing and ray_hit and distance>.42}
 rows.append(row)
complete=r['status']=='COMPLETED' and len(rows)==15;passed=complete and all(q['passed'] for q in rows)
summary={'verdict':'PASS' if passed else 'CHANGES_REQUIRED','trial_status':r['status'],'rooms':len({v['room_id'] for v in rows}),'entrances':len(rows),
 'passed_entrances':sum(v['passed'] for v in rows),'max_abs_dx_cm':max((abs(v['dx_cm']) for v in rows),default=0),
 'max_abs_dy_cm':max((abs(v['dy_cm']) for v in rows),default=0),'max_abs_yaw_deg':max((abs(v['yaw_error_deg']) for v in rows),default=0),
 'all_facing_rays_hit_assigned_door':all(v['ray_hits_assigned_door'] for v in rows),'ground_truth_used_for_control':False,
 'note':'Geometric room/sign association and physical navigation audit; does not implement OCR or room-sign recognition.'}
(ROOT/'door_audit.json').write_text(json.dumps({'summary':summary,'entrances':rows},ensure_ascii=False,indent=2)+'\n')
if rows:
 with (ROOT/'door_arrival_errors.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
fig,ax=plt.subplots(figsize=(11,10),layout='constrained');seen=set()
mp=ROS/'src/adam_bringup/maps/iuh_x03_measured.yaml';mc=yaml.safe_load(mp.read_text());mi=np.asarray(Image.open(mp.parent/mc['image']));mh,mw=mi.shape;ox,oy,_=mc['origin'];res=mc['resolution']
ax.imshow(mi,cmap='gray',vmin=0,vmax=255,origin='upper',extent=(ox,ox+mw*res,oy,oy+mh*res),alpha=.65)
for key,entry in registry['waypoints'].items():
 if 'door_link' not in entry:continue
 for label,e in [('primary',entry)]+list(entry.get('alternate_entrances',{}).items()):
  x,y,a=e['pose'];sx,sy,_=e['sign_center_world'];ax.plot([x,sx],[y,sy],c='#666666',lw=1);ax.scatter(sx,sy,marker='s',s=22,c='black',label='Bảng hiệu' if 'sign' not in seen else None);seen.add('sign')
  ax.scatter(x,y,s=24,c='#2a78b8',label='Đích dừng' if 'target' not in seen else None);seen.add('target');ax.arrow(x,y,.4*math.cos(a),.4*math.sin(a),width=.018,color='#2a78b8',length_includes_head=True)
  match=re.search(r'\((X03\.[^)]+)\)',entry['name']);text=match.group(1) if match else key
  if key=='ptn_nha_may_thong_minh':text+=' (Bắc)' if label=='primary' else ' (Tây)'
  if e['corridor']=='north':labelpos=(x,13.5) if sy>y else (x,8.5)
  elif e['corridor']=='west':labelpos=(-15.2,y) if sx<x else (-7.2,y)
  else:labelpos=(15.2,y)
  ax.annotate(text,(sx,sy),xytext=labelpos,textcoords='data',fontsize=8,ha='center',va='center',bbox={'facecolor':'white','alpha':.9,'edgecolor':'none','pad':2},arrowprops={'arrowstyle':'-','color':'#555555','lw':.6})
for i,q in enumerate(rows):ax.scatter(q['actual_x_cm']/100,q['actual_y_cm']/100,c='#d14c3f',s=17,zorder=5,label='Dừng thực tế Gazebo' if i==0 else None)
hx,hy,_=registry['waypoints']['home']['pose'];ax.scatter(hx,hy,c='#b28500',marker='*',s=80,zorder=6);ax.annotate('Home',(hx,hy),xytext=(hx,9.7),fontsize=8,ha='center')
ax.set(xlim=(-18.5,18.5),ylim=(-15.5,14.5),xlabel='X world (m)',ylabel='Y world (m)',title='Đích đứng trước cửa theo map đang mô phỏng');ax.set_aspect('equal');ax.grid(alpha=.15);ax.legend(loc='lower center',fontsize=8,ncol=3);fig.savefig(ROOT/'room_arrivals.png',dpi=150);plt.close(fig)
lines=[summary['verdict'],'','# Cập nhật đích đứng trước cửa phòng IUH X03','',
 'Nguồn là cửa và mặt bảng hiệu của iuh_x03_realistic.sdf đang chạy; map iuh_x03_measured đã căn world. Điểm dừng ở tim hành lang, trùng trục tâm cửa; robot quay mặt về phòng. Tâm robot cách mặt cửa 1,20 m tại Bắc, 0,96 m tại Đông/Tây; không đặt đích trong phòng có cửa đóng.','',
 'Registry giữ 14 phòng, Home và ban công. Nhà máy thông minh có thêm alternate_entrances.west; cả hai cửa có biển X03.07. Cấu trúc pose [x,y,yaw] tương thích consumer cũ; metadata ghi frame/map/đơn vị và hash nguồn.','',
 '## Các tọa độ mới','', '| Phòng / cửa | X (cm) | Y (cm) | Yaw (°) |','|---|---:|---:|---:|']
for key,e in registry['waypoints'].items():
 if 'door_link' not in e:continue
 for alt,v in [('primary',e)]+list(e.get('alternate_entrances',{}).items()):
  x,y,a=v['pose'];lines.append(f"| {e['name']}"+(' — cửa Tây' if alt!='primary' else '')+f" | {100*x:.2f} | {100*y:.2f} | {math.degrees(a)%360:.0f} |")
lines+=['','## Kiểm tra','',
 f"Build/CTest: PASS (3 CTest, trong đó 5 kiểm tra mới về cửa/biển/map/nguồn). Preflight đối chiếu 15 cửa + bảng hiệu với Gazebo live và planner: PASS. Bài chạy {r['status']}, {len([q for q in r['checkpoints'] if q['success']])}/16 đích Nav2 (15 cửa + Home).",
 f"Audit đứng trước đúng cửa: {summary['passed_entrances']}/15. Max |ΔX| {summary['max_abs_dx_cm']:.2f} cm, max |ΔY| {summary['max_abs_dy_cm']:.2f} cm; max |Δyaw| {summary['max_abs_yaw_deg']:.2f}°. Các độ lệch đều đo sau khi đứng yên từ pose Gazebo; không dùng để sửa goal hoặc điều khiển.",
 'Kiểm tra hướng: tia chiếu phía trước robot phải cắt đúng đoạn cửa có bảng hiệu được gán; |Δyaw|<5°, từng trục X/Y <15 cm. Đồng thời robot phải còn ở phía hành lang cách mặt cửa >42 cm. Không đồng nhất action SUCCEEDED với audit vật lý PASS.',
 'Đây là liên kết tên phòng/cửa/ảnh biển trong scene và navigation; chưa triển khai OCR hay AI nhận diện bảng hiệu, không xác minh mã phòng ngoài đời. Home và ban công được giữ nguyên; world, map và cấu hình Nav2 không đổi.','',
 '| Phòng / cửa | ΔX (cm) | ΔY (cm) | Δyaw (°) | Tia hướng vào đúng cửa | Đạt |','|---|---:|---:|---:|---|---|']
for q in rows:lines.append(f"| {q['room_name']}"+(' — cửa Tây' if q['entrance']!='primary' else '')+f" | {q['dx_cm']:+.2f} | {q['dy_cm']:+.2f} | {q['yaw_error_deg']:+.2f} | {q['ray_hits_assigned_door']} | {q['passed']} |")
if r.get('home_error_against_target'):
 h=r['home_error_against_target'];lines+=['',f"Đã về Home: XY {h['distance_xy_cm']:.2f} cm, Δyaw {h['delta_angle_deg']['yaw']:+.2f}°. Không chỉnh pose sau đo."]
lines+=['','## Tệp','',
 '[Registry hiện tại](../../src/adam_bringup/config/iuh_x03_waypoints.yaml), [generator](../../scripts/update_iuh_room_waypoints.py), [kiểm tra](../../tests/check_room_waypoints.py).',
 '[CSV sai số tại cửa](door_arrival_errors.csv), [audit JSON](door_audit.json), [sơ đồ](room_arrivals.png), [kết quả thô](run01/result.json), [CSV toàn bộ đích](run01/checkpoint_errors.csv).',
 'Dữ liệu gốc: run01/trajectory.jsonl (pose Gazebo/time), run01/rosbag (scan/odom/IMU/AMCL/TF/costmap/commands), run01/events.jsonl. Kết quả một lượt mô phỏng, không phải bảo đảm mọi điều kiện hoặc robot thật.']
(ROOT/'REPORT.md').write_text('\n'.join(lines)+'\n');print(json.dumps(summary,ensure_ascii=False,indent=2))
