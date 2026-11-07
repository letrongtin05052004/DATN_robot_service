from pathlib import Path
import sys,json,hashlib,datetime
r=Path('/home/tinle/DATN/robot_service/ROS2');sys.path.insert(0,str(r/'scripts'))
from grand_tour_metrics import audit_grand_tour
w=r/'outputs/grand_tour_design/acceptance_20261105';dest=w/'reaudit';dest.mkdir(exist_ok=True)
rows=[];attempts=sorted(r.glob('outputs/grand_tour_acceptance_*'))
for index,folder in enumerate(attempts,1):
 for rd in sorted(folder.glob('round_*')):
  if not (rd/'scenario.json').exists():continue
  sc=json.loads((rd/'scenario.json').read_text())
  cached=dest/folder.name/(rd.name+'.json')
  audit=json.loads(cached.read_text()) if cached.exists() else audit_grand_tour(rd,sc)
  d=dest/folder.name;d.mkdir(exist_ok=True);(d/(rd.name+'.json')).write_text(json.dumps(audit,indent=2,allow_nan=False))
  original=json.loads((rd/'round_summary.json').read_text()) if (rd/'round_summary.json').exists() else {}
  result=json.loads((rd/'result.json').read_text()) if (rd/'result.json').exists() else {}
  cps=result.get('checkpoints',[]);has_home=bool(cps) and cps[-1].get('name','').endswith('Home') and cps[-1].get('success')
  frame_ok=bool(audit.get('evidence_failures')==[]) and bool(cps) and result.get('reference_frame','').startswith('Gazebo world')
  failures=[k for k in ['m1_checkpoints_pass','m2_contacts_pass','m3_path_length_pass','m4_duration_recoveries_pass','m5_speed_pass','event_valid_pass','event_criteria_pass','static_stall_pass'] if not audit[k]]
  rows.append({'attempt':index,'directory':folder.name,'round':rd.name,'source_round_summary':str(rd/'round_summary.json'),'source_scenario_sha256':hashlib.sha256((rd/'scenario.json').read_bytes()).hexdigest(),'original_pass':original.get('overall_pass'),'reaudit_pass':audit['overall_pass'],'world_evidence_verified':frame_ok,'checkpoints':f"{sum(c.get('success',False) for c in cps)}/{len(sc['checkpoints'])}",'home_cm':audit['details']['m1']['home_error_cm'] if has_home else None,'box_m':audit['details']['m2']['min_box_clearance_m'],'person_m':audit['details']['m2']['min_person_clearance_m'],'wall_m':audit['details']['m2']['min_wall_clearance_m'],'failures':failures,'evidence_failures':audit['evidence_failures']})
(w/'ALL_ATTEMPTS.json').write_text(json.dumps({'generated_at':datetime.datetime.now().astimezone().isoformat(),'attempt_folders':len(attempts),'rounds':rows},indent=2,allow_nan=False))
lines=['# Grand Tour — bảng minh bạch toàn bộ lần chạy','',f'Tổng cộng **{len(attempts)} phiên / {len(rows)} vòng có dữ liệu**: 9 phiên lịch sử và mọi phiên mới. Không chọn riêng vòng tốt. **Chưa có chuỗi R1 → R2 → R3 hợp lệ.**','', 'Bộ chấm được chạy lại trên `scenario.json` đã ghi của từng vòng; không sinh lại kịch bản cho dữ liệu cũ. Các run cũ dùng TF map nhưng gắn nhãn world và thiếu telemetry actor, nên không thể ký số đo vật lý hồi tố. Cột số cũ chỉ mang tính đối chiếu; trạng thái thiếu chứng cứ không được tính PASS.','', '| # | Phiên | Vòng | Verdict gốc | Checkpoint | Home cm | Hộp m | Người m | Tường m | Chấm lại / chứng cứ |','|---:|---|---|---|---|---:|---:|---:|---:|---|']
def fmt(v):return '—' if v is None else f'{v:.3f}'
for d in rows:
 status='PASS' if d['reaudit_pass'] else 'FAIL' if d['world_evidence_verified'] else 'KHÔNG HỢP LỆ / thiếu world+actor'
 lines.append(f"| {d['attempt']} | {d['directory'].removeprefix('grand_tour_acceptance_')} | {d['round']} | {'PASS' if d['original_pass'] else 'FAIL'} | {d['checkpoints']} | {fmt(d['home_cm'])} | {fmt(d['box_m'])} | {fmt(d['person_m'])} | {fmt(d['wall_m'])} | {status} |")
lines += ['', '## Hai phiên mới','', '- Phiên 10 (20261105_235948): R1 FAIL ngay P01 do đích trùng spawn D2; R2/R3 NOT_RUN. Đã xác nhận toàn bộ 110 hash/mtime giữ nguyên khi chạy.','- Người dùng sau đó phê duyệt P01=(-3.5,11.025); Claude REVIEW4b APPROVE; manifest mới khóa trước phiên 11.','- Phiên 11 (20261106_001219): R1 đủ 9/9 checkpoint; Home 8.85cm; hộp 11.90cm; quãng đường97.04m; thời gian263.94s. FAIL vì người7.13cm, tường4.34cm; M4 và M5; D2/D5. R2/R3 NOT_RUN theo luật reset chuỗi.','- Không có nguồn/config/thư viện khóa nào được sửa trong hai phiên. Các kết quả FAIL giữ nguyên, không dùng số đo Home đạt để thay cho verdict toàn vòng.','', '## Hồ sơ','', '- `ALL_ATTEMPTS.json`: từng phiên, từng vòng, nguồn scenario và SHA256, kết quả gốc/chấm lại, lỗi chứng cứ.','- `reaudit/`: kết quả bộ chấm cho mọi vòng, giữ nguyên dữ liệu gốc.','- `review_3/` và `review_4b/`: duyệt code; đây không phải ký nghiệm thu thực tế.','- ACCEPTANCE/FINAL chỉ được APPROVE sau khi đủ tiêu chí và chuỗi 3 vòng thực tế. Hiện chưa đạt.']
(w/'TRANSPARENCY_REPORT.md').write_text('\n'.join(lines)+'\n')
print('Registered',len(attempts),'attempts;',len(rows),'rounds; strict passes',sum(d['reaudit_pass'] for d in rows))
