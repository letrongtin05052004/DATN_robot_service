#!/usr/bin/env python3
"""Create a Vietnamese report and plots from a completed/partial long-route run."""
import argparse
import json
import math
from pathlib import Path
import statistics
import csv
from test_balcony_home_route import error_against
from long_route_metrics import summarize
from long_route_scenario import obstacle_polygon


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--scenario',type=Path,required=True);p.add_argument('--run-dir',type=Path,required=True);args=p.parse_args()
    root=args.run_dir;scene=json.loads(args.scenario.read_text());r=json.loads((root/'result.json').read_text())
    trace=[json.loads(line) for line in (root/'trajectory.jsonl').read_text().splitlines()]
    s=summarize(r,trace,scene);measured=[q for q in r['checkpoints'] if 'error_world' in q]
    meta=r.get('rosbag_metadata',{}).get('rosbag2_bagfile_information',{})
    goal_events=[json.loads(line) for line in (root/'events.jsonl').read_text().splitlines()]
    for q in measured:
        events=[e for e in goal_events if e['kind']=='checkpoint_measured' and e['record']['target']['name']==q['target']['name']]
        if events:q['measured_sim_seconds']=events[-1]['sim_seconds']
        q['actual_vs_estimate']=error_against(q['actual_world'],q['estimated_map'])
    mean_bias={axis:statistics.mean(q['error_world']['delta_position_cm'][axis] for q in measured) if measured else None for axis in ['x','y','z']}
    analysis={'summary':s,'signed_mean_bias_cm':mean_bias,'message_count':meta.get('message_count'),
        'topic_count':len(meta.get('topics_with_message_count',[])),
        'active_topic_count':sum(t['message_count']>0 for t in meta.get('topics_with_message_count',[])),
        'empty_topics':[t['topic_metadata']['name'] for t in meta.get('topics_with_message_count',[]) if not t['message_count']],
        'total_action_recoveries':sum(a['recoveries'] for q in r['checkpoints'] for a in q['attempts']),
        'goal_attempts':sum(len(q['attempts']) for q in r['checkpoints']),
        'checkpoint_estimate_vs_world':{q['target']['name']:q['actual_vs_estimate'] for q in measured}}
    assert sum(v.get('near_stopped_sim_s',0) for v in s['obstacles'].values())<=s['stopped_time_sim_s']+.1
    with (root/'obstacle_metrics.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['obstacle','corridor','largest_gap_cm','first_lidar_distance_m','max_lidar_hits','max_costmap_cells','min_clearance_cm','near_stopped_sim_s','near_rotate_sim_s']);writer.writeheader()
        for o in scene['obstacles']:
            v=r['perception'][o['name']];d=s['obstacles'][o['name']]
            writer.writerow({'obstacle':o['name'],'corridor':o['corridor'],'largest_gap_cm':100*o['largest_side_gap_m'],'first_lidar_distance_m':v.get('first_lidar_detection',{}).get('distance_center_m'),'max_lidar_hits':v['max_lidar_hits'],'max_costmap_cells':v['max_costmap_lethal_cells'],'min_clearance_cm':d.get('min_padded_footprint_clearance_cm'),'near_stopped_sim_s':d.get('near_stopped_sim_s'),'near_rotate_sim_s':d.get('near_rotate_in_place_sim_s')})
    (root/'analysis.json').write_text(json.dumps(analysis,ensure_ascii=False,indent=2)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    from PIL import Image
    import numpy as np,yaml
    files=list((root/'map').glob('*.yaml'));map_data=yaml.safe_load(files[0].read_text());image=np.asarray(Image.open(root/'map'/Path(map_data['image']).name));height,width=image.shape
    ox,oy,_=map_data['origin'];res=map_data['resolution']
    fig,ax=plt.subplots(figsize=(9,10),layout='constrained');ax.imshow(image,cmap='gray',vmin=0,vmax=255,origin='upper',extent=(ox*100,(ox+width*res)*100,oy*100,(oy+height*res)*100),alpha=.5)
    colors=plt.get_cmap('tab10')
    for i,target in enumerate(scene['checkpoints']):
        points=[v for v in trace if v['phase']==target['name']]
        if points:ax.plot([v['x']*100 for v in points],[v['y']*100 for v in points],color=colors(i),lw=1.8)
        ax.scatter(target['x']*100,target['y']*100,marker='*',color='black',s=60,zorder=8)
        ax.annotate(target['name'][:3],(target['x']*100,target['y']*100),xytext=(5,6),textcoords='offset points',fontsize=8)
    for i,o in enumerate(scene['obstacles']):
        ax.add_patch(Polygon(np.array(obstacle_polygon(o))*100,facecolor='#f29722',edgecolor='black',zorder=7))
        ax.annotate('O'+str(i+1),(o['x']*100,o['y']*100),xytext=(7,-9),textcoords='offset points',fontsize=8)
    for q in measured:
        t=q['target'];a=q['actual_world'];ax.scatter(a['x']*100,a['y']*100,s=20,color='red',zorder=9)
        ax.plot([t['x']*100,a['x']*100],[t['y']*100,a['y']*100],color='red',lw=.8)
    ax.set(xlim=(-1260,1260),ylim=(-1520,1280),xlabel='X world (cm)',ylabel='Y world (cm)',title='ADAM — đường dài, 8 hộp tĩnh, 10 điểm kiểm tra\nSao đen: đích; chấm đỏ: dừng thực tế; đường màu: pose Gazebo')
    ax.set_aspect('equal');ax.grid(alpha=.15);fig.savefig(root/'route.png',dpi=160);plt.close(fig)
    if measured:
        fig,axes=plt.subplots(2,1,figsize=(11,7),layout='constrained',sharex=True);names=[q['target']['name'][:3] for q in measured]
        for ax,key,title,unit in [(axes[0],'distance_xy_cm','Sai số vị trí sau đứng yên','cm'),(axes[1],'yaw','Sai số yaw tuyệt đối','độ')]:
            values=[q['error_world'][key] if key!='yaw' else abs(q['error_world']['delta_angle_deg']['yaw']) for q in measured]
            bars=ax.bar(names,values,color='#277cb4' if key!='yaw' else '#e49127');ax.bar_label(bars,fmt='%.2f',padding=3);ax.set_ylabel(unit);ax.set_title(title);ax.grid(axis='y',alpha=.2);ax.margins(y=.2)
        fig.savefig(root/'checkpoint_errors.png',dpi=160);plt.close(fig)
    report=[r['status'],'','# Báo cáo thử mô phỏng đường dài — 30/10/2026','',
        f"Hoàn thành {s['completed_checkpoints']}/{s['planned_checkpoints']} goal Nav2. Số điểm đo có dữ liệu: {len(measured)}. Đường danh nghĩa nối các đích {scene['nominal_waypoint_distance_m']:.2f} m; quãng đường vật lý đo theo mẫu {s['travel_distance_m']:.2f} m.",
        f"Thời gian từ pha chạy đầu tới pha cuối {s.get('mission_duration_sim_s',0):.2f} giây mô phỏng; thời gian chuyển động {s['motion_time_sim_s']:.2f} s, dừng {s['stopped_time_sim_s']:.2f} s, trong đó đứng xoay {s['rotate_in_place_sim_s']:.2f} s. Dừng gồm cả chờ goal/quay đổi hướng tại checkpoint, không đồng nghĩa toàn bộ là ngập ngừng trước cản.",
        f"Tổng action attempt: {analysis['goal_attempts']}; tổng recovery theo feedback: {analysis['total_action_recoveries']}. Trạng thái SUCCEEDED chỉ cho biết goal đạt theo ước lượng trong map; sai số vật lý được đo độc lập bên dưới.",'',
        '## Phương pháp và bố trí','',
        'Một vòng Bắc → Tây → ban công Nam → Đông → Home. 8 hộp tĩnh 40×32×60 cm, hai hộp mỗi đoạn. Hộp Bắc giữa hành lang; hộp Đông/Tây lệch phía ngoài; hộp Nam sát phía lan can để còn lối đi. Không sửa hình học hành lang/world gốc hoặc map. Dùng iuh_x03_measured.yaml và AMCL/EKF, không SLAM.',
        'Cùng Gazebo world/model origin adam_robot trong toàn phép đo. Goal ở map hình học cùng quy ước world. Pose vật lý không đưa thành odom/TF và không dùng sửa goal; script chỉ gửi action Nav2 qua pipeline có Collision Monitor. Chờ robot đứng yên trước mỗi số đo. XYZ dùng cm; RPY dùng độ; yaw tuyệt đối hiển thị [0°,360°), Δ=thực tế−mục tiêu, yaw chênh chuẩn hóa [-180°,180°]. Z so mặt sàn 0 cm, không so độ cao spawn 5 cm.',
        'Cấu hình không đổi giữa bài chạy; tham số thực đọc lại trong result.json, YAML và map được chụp vào thư mục dữ liệu. Một lần retry nếu action thất bại; nếu vẫn lỗi, dừng tuyến và thử về Home, không coi fallback là hoàn thành vòng.','',
        '## Sai số từng điểm','',
        '| Điểm | ΔX (cm) | ΔY (cm) | ΔZ (cm) | Lệch XY (cm) | Δyaw (°) | Lệch XY trong map (cm) | Attempt / recovery |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for q in measured:
        e=q['error_world'];d=e['delta_position_cm'];rec=sum(a['recoveries'] for a in q['attempts'])
        report.append(f"| {q['target']['name']} | {d['x']:+.2f} | {d['y']:+.2f} | {('≈0' if abs(d['z'])<.001 else format(d['z'],'+.3f'))} | {e['distance_xy_cm']:.2f} | {e['delta_angle_deg']['yaw']:+.2f} | {q['error_map']['distance_xy_cm']:.2f} | {len(q['attempts'])} / {rec} |")
    if measured:
        d=s['position_xy_cm'];a=s['absolute_yaw_deg']
        report+=['',f"Với {len(measured)} điểm: XY trung bình {d['mean']:.2f} cm; RMSE {d['rmse']:.2f} cm; trung vị {d['median']:.2f} cm; p95 nội suy {d['p95']:.2f} cm; lớn nhất {d['max']:.2f} cm.",
            f"Yaw tuyệt đối trung bình {a['mean']:.2f}°; p95 {a['p95']:.2f}°; lớn nhất {a['max']:.2f}°. RMSE XY=sqrt(mean(ΔX²+ΔY²)); không lấy trung bình signed để làm nhỏ sai số.",
            'Pose map được lấy sau khi robot đứng yên và có thể thay đổi sau thời điểm goal checker vừa báo đạt. Chênh map–world gồm sai lệch định vị/chuỗi TF và timing, không tự quy hết cho controller. Dữ liệu covariance AMCL/odom và scan nằm trong rosbag để khảo sát tiếp.','',
            '## Tọa độ đích và thực tế','', '| Điểm | XYZ mục tiêu (cm) | XYZ thực tế (cm) | Yaw mục tiêu → thực tế (°) |','|---|---|---|---|']
        for q in measured:
            t=q['target'];a=q['actual_world'];txyz='; '.join(f'{100*t[k]:.2f}' for k in ['x','y','z']);axyz='; '.join(f'{(0. if abs(100*a[k])<.001 else 100*a[k]):.2f}' for k in ['x','y','z'])
            report.append(f"| {t['name']} | ({txyz}) | ({axyz}) | {math.degrees(t['yaw'])%360:.2f} → {math.degrees(a['yaw'])%360:.2f} |")
    report+=['','## Vật cản và nhận biết','', '| Hộp | Đoạn | Tâm XY (cm) | Lối lớn nhất (cm) | Phát hiện LiDAR từ tâm (m) | Max tia / ô costmap | Khoảng hở footprint nhỏ nhất (cm) |','|---|---|---|---:|---:|---:|---:|']
    for i,o in enumerate(scene['obstacles']):
        v=r['perception'][o['name']];d=s['obstacles'][o['name']];first=v.get('first_lidar_detection',{}).get('distance_center_m');clearance=d.get('min_padded_footprint_clearance_cm')
        report.append(f"| O{i+1}: {o['name']} | {o['corridor']} | ({100*o['x']:.1f}; {100*o['y']:.1f}) | {100*o['largest_side_gap_m']:.1f} | {first:.2f} | {v['max_lidar_hits']} / {v['max_costmap_lethal_cells']} | {clearance:.2f} |" if first is not None and clearance is not None else f"| O{i+1}: {o['name']} | {o['corridor']} | — | {100*o['largest_side_gap_m']:.1f} | Chưa đủ dữ liệu | {v['max_lidar_hits']} / {v['max_costmap_lethal_cells']} | — |")
    report+=['','| Hộp | Thời gian trong vùng 2,5 m (s mô phỏng) | Dừng trong vùng (s) | Trong đó đứng xoay (s) |','|---|---:|---:|---:|']
    for i,o in enumerate(scene['obstacles']):
        d=s['obstacles'][o['name']]
        report.append(f"| O{i+1} | {d.get('near_duration_sim_s',0):.2f} | {d.get('near_stopped_sim_s',0):.2f} | {d.get('near_rotate_in_place_sim_s',0):.2f} |")
    report+=['','Khoảng hở tính polygon footprint có padding 54×52 cm và hộp, trên pose khoảng 10 Hz mô phỏng. Đây là audit hình học trên mẫu, không thay phép đo contact liên tục hoặc bảo đảm cho phần thân ngoài footprint. ROI costmap được cắt tránh hai vách cố định; match LiDAR có dung sai hình học/noise. Các khoảng phát hiện phụ thuộc FOV/che khuất; không giả định cả 8 hộp đã được biết lúc xuất phát.','',
        '## Home và kết luận dữ liệu','']
    if 'home_error_against_target' in r:
        e=r['home_error_against_target'];rep=r['return_error_against_start']
        report+=[f"Home sau goal, trước hiệu chỉnh: lệch XY {e['distance_xy_cm']:.2f} cm, yaw {e['delta_angle_deg']['yaw']:+.2f}°. So pose thực tế trước xuất phát: {rep['distance_xy_cm']:.2f} cm, yaw {rep['delta_angle_deg']['yaw']:+.2f}°."]
    if 'error' in r:report+=['Bài chạy có lỗi/gián đoạn: '+r['error']]
    recoveries=[q['target']['name'] for q in measured if any(a['recoveries'] for a in q['attempts'])]
    high_yaw=[q['target']['name'] for q in measured if abs(q['error_world']['delta_angle_deg']['yaw'])>2]
    report+=['Các điểm có recovery theo feedback: '+(', '.join(recoveries) or 'không ghi nhận')+'.',
        'Các điểm có sai lệch yaw vật lý trên 2°: '+(', '.join(high_yaw) or 'không ghi nhận')+'.',
        'Không đồng nhất việc hoàn thành goal với việc đã đạt độ chính xác vật lý mong muốn. Đây là một vòng mô phỏng, chưa phải thống kê độ tin cậy nhiều lần hoặc kết quả trên robot thật. Không thay cấu hình giữa bài đo để làm đẹp số liệu.','',
        '## Dữ liệu đã lưu','',f"Rosbag ghi {meta.get('message_count','?')} message; {analysis['active_topic_count']}/{analysis['topic_count']} topic đăng ký có mẫu. Topic không có mẫu: {', '.join(analysis['empty_topics']) or 'không'}. Không suy ra trạng thái từ việc không có mẫu. MCAP nén chunk zstd. `rosbag/metadata.yaml` là mục lục; `*.mcap` chứa dữ liệu gốc.",
        '- `checkpoint_errors.csv`: mục tiêu/pose/sai số cm và độ ở từng điểm.',
        '- `trajectory.jsonl`: pose vật lý và thời gian mô phỏng; `events.jsonl`: thời điểm action/measurement; `controls.jsonl`: lệnh cuối chỉ đọc.',
        '- `result.json`, `analysis.json`: kết quả và thống kê máy đọc; `*_first_plan.json`: global plan đầu mỗi chặng.',
        '- `map/`, các YAML: cấu hình và bản đồ đã dùng; `scenario.json` ở thư mục cha và các SDF: bố trí hộp.',
        '- `route.png`, `checkpoint_errors.png`: hình quỹ đạo và sai số.',
        'Xem PROTOCOL.md ở thư mục cha để tái tạo bài thử hoặc replay topic quan sát trong ROS domain riêng.']
    report+=['','Rosbag dùng timestamp mô phỏng. Vì thế ros2 bag info có thể hiển thị mốc lịch năm 1970; ngày thực hiện bài đo là 30/10/2026, không suy ra ngày đo từ timestamp mô phỏng.']
    if measured:
        worst=max(measured,key=lambda q:q['error_world']['distance_xy_cm']);d=worst['actual_vs_estimate']['distance_xy_cm']
        report+=['','## Điểm cần ưu tiên khảo sát tiếp','',f"Điểm sai số lớn nhất {worst['target']['name']}: chênh pose ước lượng map và pose vật lý khoảng {d:.2f} cm. Dữ liệu gợi ý sai lệch định vị/chuỗi TF đáng kể; chưa quy hết nguyên nhân cho một module. Cần đối chiếu scan, covariance, TF và các lần recovery thay vì chỉ tăng tốc hoặc nới dung sai goal.",'P04 có 8 recovery theo feedback. Không tự suy ra tất cả recovery xảy ra ngay tại hộp; dữ liệu dừng quanh hộp được báo riêng theo vùng 2,5 m.']
    (root/'REPORT.md').write_text('\n'.join(report)+'\n')
    print(json.dumps({'status':r['status'],'completed':s['completed_checkpoints'],'distance_m':s['travel_distance_m'],'errors_cm':s['position_xy_cm'],'recoveries':analysis['total_action_recoveries'],'messages':meta.get('message_count')},ensure_ascii=False))


if __name__=='__main__':main()
