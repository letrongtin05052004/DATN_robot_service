from pathlib import Path
import json,csv,io,re,shutil,hashlib
root=Path(__file__).resolve().parents[2];doc=Path(__file__).resolve().parent
report=json.loads((doc/'nav_person_run04/report.json').read_text());assert report['all_pass']
c=report['cases'][0];m=c['metrics'];session=max((root/'outputs/manual_room_tests').glob('20*'),key=lambda p:p.stat().st_mtime)
assert (session/'events.jsonl').exists()
for folder in [doc,root/'docs/dynamic_obstacles_20261031',root/'docs/auto_home_20261031',root/'docs/home_costmap_refresh_20261031']:(folder/'dashboard_session.txt').write_text(str(session)+'\n')
for src,dst in [('20261031_seed31031','random_static_scene_seed31031.json'),('20261031_balcony_center','balcony_center_scene.json'),('20261031_ptn_co_dien_tu_block','ptn_co_dien_tu_block_scene.json')]:shutil.copyfile(root/'outputs/manual_static_random'/src/'scenario.json',session/dst)
shutil.copyfile(root/'outputs/pedestrian_demo/pedestrian_scene.json',session/'pedestrian_scene.json')
for src,dst in [('pedestrian_scene.json','scenario.json'),('pedestrian.sdf','proxy.sdf')]:shutil.copyfile(root/'outputs/pedestrian_demo'/src,root/'outputs/dynamic_demo'/dst)
columns=['destination','target_x_cm','actual_x_cm','dx_cm','target_y_cm','actual_y_cm','dy_cm','target_yaw_deg','actual_yaw_deg','yaw_error_deg','nav2_status']
s=io.StringIO();w=csv.DictWriter(s,fieldnames=columns);w.writeheader();w.writerows({k:r[k] for k in columns} for r in [c['goal'],c['home']]);(doc/'target_actual.csv').write_text(s.getvalue())
p=doc/'REPORT.md';text=p.read_text().replace('nav_person_run02','nav_person_run04').replace('dashboard7ca','dashboard10ca')
text=re.sub(r'Hở footprint bảo thủ nhỏ nhất \*\*[^*]+\*\*',f"Hở footprint bảo thủ nhỏ nhất **{m['min_conservative_footprint_clearance_m']*100:.2f}cm**",text)
text=re.sub(r'scan TF xử lý \*\*[^*]+\*\*',f"scan TF xử lý **{m['scan_tf_processing_fraction']*100:.2f}%**",text)
for label,key in [('X03.02A','goal'),('Home','home')]:
 r=c[key];row='| '+' | '.join([label,*[f'{r[k]:+.2f}' for k in ['target_x_cm','actual_x_cm','dx_cm','target_y_cm','actual_y_cm','dy_cm','yaw_error_deg']]])+' |'
 text=re.sub(r'^\| '+re.escape(label)+r' \|.*$',row,text,flags=re.M)
text=re.sub(r'Dữ liệu tay mới: `[^`]+`',f'Dữ liệu tay mới: `{session}`',text)
if 'nav_person_run02 chỉ dùng chẩn đoán' not in text:
 text=text.replace('## Lượt chưa đạt / giới hạn','''## Lượt chưa đạt / giới hạn

nav_person_run02 chỉ dùng chẩn đoán: tuy đi tới phòng/Home và hở39,31cm, kiểm tra sau đó phát hiện hai tiến trình guard cùng tên; không dùng làm kết quả cuối. Đã dừng trực tiếp PID guard cũ, giữ một tiến trình70783. Dashboard hiện chặn nhận đích nếu số publisher guard khác1; có regression test cho hai publisher cùng tên.

nav_person_run03 không bắt đầu được do readiness timeout, không gửi goal. Runner cũ dùng all([]) khiến file tổng kết rỗng ghi nhầm all_pass=true; đã sửa yêu cầu đủ số ca yêu cầu và đính chính report lượt03, giữ nguyên log timeout. Lượt04 mới là kiểm chứng cuối với một guard, cấu hình không đổi trong hành trình.
''')
if 'runtime_final.json' not in text:text+='\nRuntime cuối và kiểm tra một guard: runtime_final.json; ảnh dashboard.png và gazebo_person.png. Kết quả nguồn được đối chiếu SHA256 trong source_manifest.json.\n'
p.write_text(text)
manifest=json.loads((doc/'source_manifest.json').read_text())
for row in manifest:
 source=Path(row['path']);row['sha256']=hashlib.sha256(source.read_bytes()).hexdigest();dest=doc/'source_snapshot'/source.relative_to(root);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,dest)
(doc/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Final report run04:',c['status'],'clearance cm:',m['min_conservative_footprint_clearance_m']*100,'session:',session)
