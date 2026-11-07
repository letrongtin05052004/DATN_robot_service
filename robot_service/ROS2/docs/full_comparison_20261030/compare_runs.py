"""Compare matched 10-goal simulation trials; Gazebo provides audit pose only."""
import csv,json,math,statistics,hashlib
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'speed_profile_20261030/run01'
NEW=ROOT/'run01'
b=json.loads((BASE/'result.json').read_text());a=json.loads((NEW/'result.json').read_text())
before={q['target']['name']:q for q in b['checkpoints'] if 'actual_world' in q};after={q['target']['name']:q for q in a['checkpoints'] if 'actual_world' in q}
rows=[]
for name,old in before.items():
 if name not in after:continue
 new=after[name];t=old['target'];assert all(t[k]==new['target'][k] for k in ['x','y','z','roll','pitch','yaw']),name
 row={'checkpoint':name}
 for axis in ['x','y','z']:
  row[f'target_{axis}_cm']=100*t[axis]
  for label,q in [('before',old),('after',new)]:
   row[f'{label}_actual_{axis}_cm']=100*q['actual_world'][axis];row[f'{label}_d{axis}_cm']=q['error_world']['delta_position_cm'][axis]
 for label,q in [('before',old),('after',new)]:
  row[label+'_actual_yaw_deg']=math.degrees(q['actual_world']['yaw'])%360
  row[label+'_yaw_error_deg']=q['error_world']['delta_angle_deg']['yaw']
  row[label+'_xy_cm']=q['error_world']['distance_xy_cm']
  row[label+'_axis_15_pass']=q['success'] and all(abs(q['error_world']['delta_position_cm'][k])<15 for k in ['x','y'])
  row[label+'_attempts']=len(q['attempts']);row[label+'_recoveries']=sum(x['recoveries'] for x in q['attempts'])
 row['target_yaw_deg']=math.degrees(t['yaw'])%360
 row['xy_reduction_cm']=row['before_xy_cm']-row['after_xy_cm'];rows.append(row)
assert len(rows)==10,'Incomplete matched trial; preserve raw results and do not call a full comparison complete'
assert a['status']=='COMPLETED'
with (ROOT/'coordinate_comparison.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def metrics(label,r):
 e=[v[label+'_xy_cm'] for v in rows];yaw=[abs(v[label+'_yaw_error_deg']) for v in rows]
 return {'mean_xy_cm':statistics.mean(e),'rmse_xy_cm':math.sqrt(statistics.mean(x*x for x in e)),'max_xy_cm':max(e),
 'mae_x_cm':statistics.mean(abs(v[label+'_dx_cm']) for v in rows),'mae_y_cm':statistics.mean(abs(v[label+'_dy_cm']) for v in rows),
 'max_abs_x_cm':max(abs(v[label+'_dx_cm']) for v in rows),'max_abs_y_cm':max(abs(v[label+'_dy_cm']) for v in rows),
 'mean_abs_yaw_deg':statistics.mean(yaw),'max_abs_yaw_deg':max(yaw),'axis_15_pass_count':sum(v[label+'_axis_15_pass'] for v in rows),
 'mission_sim_s':r['summary']['mission_duration_sim_s'],'travel_m':r['summary']['travel_distance_m'],
 'recoveries':sum(v[label+'_recoveries'] for v in rows)}
mb,ma=metrics('before',b),metrics('after',a)
map_old=next((BASE/'map').glob('*.pgm'));map_new=next((NEW/'map').glob('*.pgm'));same_map=hashlib.sha256(map_old.read_bytes()).digest()==hashlib.sha256(map_new.read_bytes()).digest();assert same_map
old_scene=json.loads((BASE.parent/'scene/scenario.json').read_text());new_scene=json.loads((ROOT/'scene/scenario.json').read_text());assert old_scene==new_scene,'Scenario mismatch'
summary={'baseline':str(BASE),'new_run':str(NEW),'identical_targets':True,'identical_scenario':True,'identical_map_sha256':same_map,
 'before':mb,'after':ma,'mean_xy_reduction_pct':100*(mb['mean_xy_cm']-ma['mean_xy_cm'])/mb['mean_xy_cm'],
 'points_xy_improved':[v['checkpoint'] for v in rows if v['xy_reduction_cm']>0],
 'points_xy_worse':[v['checkpoint'] for v in rows if v['xy_reduction_cm']<0],
 'criterion':'abs(dx_cm)<15 AND abs(dy_cm)<15, evaluated after settling',
 'method_note':'One matched before/after trial, not statistical proof or hardware validation; parameters held constant during each trial.'}
(ROOT/'comparison_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
fig,ax=plt.subplots(2,1,figsize=(12,7),layout='constrained',sharex=True);xs=list(range(10));labels=[v['checkpoint'][:3] for v in rows]
for axes,key,title in [(ax[0],'xy_cm','Position XY error (cm)'),(ax[1],'yaw_error_deg','Absolute yaw error (deg)')]:
 for offset,label,color in [(-.18,'before','#be5545'),(.18,'after','#2b83ad')]:
  values=[abs(v[label+'_'+key]) for v in rows];bars=axes.bar([x+offset for x in xs],values,width=.36,label=label,color=color);axes.bar_label(bars,fmt='%.1f',fontsize=8,padding=2)
 axes.set_ylabel(title);axes.grid(axis='y',alpha=.2);axes.margins(y=.2);axes.legend()
ax[1].set_xticks(xs,labels);fig.savefig(ROOT/'before_after_errors.png',dpi=150);plt.close(fig)
lines=['# Chạy lại toàn tuyến: so sánh trước/sau sửa P07','',
 'Đã chạy lại 10 đích cùng script run_long_static_test.py, 8 vật cản tĩnh và tốc độ tối đa 0,60 m/s. Baseline là lượt 0,60 m/s trước sửa P07, không phải lượt tốc độ 0,25 m/s. Hai lượt khởi động Gazebo mới từ Home danh nghĩa; map, toàn bộ scenario và tọa độ đích được đối chiếu giống nhau.','',
 'Δ=pose thực tế Gazebo−mục tiêu; XYZ cm, yaw độ. Mục tiêu map hình học căn cùng world, pose là model origin adam_robot sau khi robot đứng yên. Pose Gazebo chỉ audit, không điều khiển/teleport/dịch goal.','',
 '## Sai số từng điểm','',
 '| Điểm | ΔX trước | ΔY trước | ΔX sau | ΔY sau | XY trước | XY sau | Giảm XY | Sau: từng trục <15 cm |',
 '|---|---:|---:|---:|---:|---:|---:|---:|---|']
for v in rows:lines.append(f"| {v['checkpoint']} | {v['before_dx_cm']:+.2f} | {v['before_dy_cm']:+.2f} | {v['after_dx_cm']:+.2f} | {v['after_dy_cm']:+.2f} | {v['before_xy_cm']:.2f} | {v['after_xy_cm']:.2f} | {v['xy_reduction_cm']:+.2f} | {'PASS' if v['after_axis_15_pass'] else 'CHANGES_REQUIRED'} |")
lines+=['','Các cột vị trí/sai số ở bảng trên đều là cm. Giảm XY dương = sai số nhỏ đi; âm = sai số tăng. Tiêu chí 15 cm áp dụng riêng X và Y, không thay bằng bán kính XY.','',
 '## Tọa độ mục tiêu và thực tế','', '| Điểm | Mục tiêu XYZ (cm) | Thực tế trước XYZ (cm) | Thực tế sau XYZ (cm) |','|---|---|---|---|']
def xyz(v,prefix):return '('+'; '.join(f"{(0. if abs(v[prefix+k+'_cm'])<.001 else v[prefix+k+'_cm']):.2f}" for k in ['x','y','z'])+')'
for v in rows:lines.append(f"| {v['checkpoint']} | {xyz(v,'target_')} | {xyz(v,'before_actual_')} | {xyz(v,'after_actual_')} |")
lines+=['','## Thống kê','', '| Chỉ số | Trước | Sau |','|---|---:|---:|']
for key,label in [('mae_x_cm','MAE X (cm)'),('mae_y_cm','MAE Y (cm)'),('mean_xy_cm','XY trung bình (cm)'),('rmse_xy_cm','RMSE XY (cm)'),('max_xy_cm','XY lớn nhất (cm)'),('max_abs_x_cm','Max abs(ΔX) (cm)'),('max_abs_y_cm','Max abs(ΔY) (cm)'),('mean_abs_yaw_deg','Yaw tuyệt đối trung bình (°)'),('max_abs_yaw_deg','Yaw tuyệt đối lớn nhất (°)'),('axis_15_pass_count','Số điểm đạt từng trục <15 cm'),('mission_sim_s','Thời gian nhiệm vụ (s mô phỏng)'),('travel_m','Quãng đường thực tế (m)'),('recoveries','Recovery')]:
 count=key in ['axis_15_pass_count','recoveries'];bv=str(mb[key]) if count else f'{mb[key]:.2f}';av=str(ma[key]) if count else f'{ma[key]:.2f}'
 lines.append(f"| {label} | {bv} | {av} |")
lines+=['',f"Sai số XY trung bình giảm {summary['mean_xy_reduction_pct']:.2f}% trong cặp lượt này. Điểm XY cải thiện: {', '.join(summary['points_xy_improved']) or 'không'}. Điểm XY tăng: {', '.join(summary['points_xy_worse']) or 'không'}.",'',
 '## Cấu hình và giới hạn kết luận','',
 'Thay đổi giữa hai lượt: alpha1..4 AMCL .2→.001 (profile mô phỏng wheel/IMU), dung sai dừng XY .10→.04 m, yaw .035→.025 rad, goal checker và RPP stateful=false. Các tham số còn lại được đối chiếu trong config_changes.json. Không đổi tham số giữa bài chạy. Khởi động lại định vị giúp có điều kiện đầu tương đương; vẫn có ngẫu nhiên của particle filter, cảm biến và lập kế hoạch. Một cặp lượt đo chưa chứng minh độ tin cậy thống kê hoặc độ chính xác trên robot thật.','',
 '## Dữ liệu','',
 '[CSV tọa độ và sai số trước/sau](coordinate_comparison.csv), [thống kê JSON](comparison_summary.json), [đồ thị](before_after_errors.png).',
 '[CSV lượt mới](run01/checkpoint_errors.csv), [kết quả thô lượt mới](run01/result.json), [protocol](PROTOCOL.md), [tham số runtime](runtime_parameters.json).',
 'Pose độc lập: run01/trajectory.jsonl; scan/odom/IMU/AMCL/TF/costmap/commands: run01/rosbag; events: run01/events.jsonl; bản sao cấu hình/map/script đi kèm. Baseline giữ nguyên tại docs/speed_profile_20261030/run01/.']
(ROOT/'REPORT.md').write_text('\n'.join(lines)+'\n');print(json.dumps(summary,indent=2))
