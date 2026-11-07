"""Create reviewable plots and tables from recorded physical simulation data."""
import csv,hashlib,json,math,shutil
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle,Polygon

DOC=Path(__file__).resolve().parent;ROOT=DOC.parents[1]
LABEL={'opposing':'Đi ngược chiều','crossing':'Đi ngang hành lang Bắc','balcony':'Chặn tạm ban công rồi nhường'}


def load():
    cases=[]
    for run in ['run10','run11']:
        p=DOC/run/'report.json'
        if not p.exists():continue
        data=json.loads(p.read_text())
        for case in data['cases']:
            cases.append({**case,'run':run,'session':data['session'],'scene_unchanged':data.get('static_scene_unchanged',False)})
    return cases


def plots(cases):
    fig,axes=plt.subplots(len(cases),3,figsize=(16,3.1*len(cases)),squeeze=False)
    plt.rcParams['font.family']='DejaVu Sans'
    for line,case in enumerate(cases):
        root=DOC/case['run']/case['case'];rows=list(csv.DictReader((root/'trajectory.csv').open()))
        rows=[r for r in rows if r['phase']=='outbound'];start=float(rows[0]['sim_s'])
        x=[float(r['x']) for r in rows];y=[float(r['y']) for r in rows];px=[float(r['proxy_x']) for r in rows];py=[float(r['proxy_y']) for r in rows];t=[float(r['sim_s'])-start for r in rows]
        ax=axes[line,0]
        if case['case']=='balcony':
            for wall in [-14.675,-13.325]:ax.axhline(wall,c='#334155',lw=3)
            ax.set_xlim(6.3,10.8);ax.set_ylim(-14.85,-13.15)
        else:
            for wall in [9.825,12.225]:ax.axhline(wall,c='#334155',lw=3)
            ax.set_xlim(-2.,9.);ax.set_ylim(9.6,12.5)
        ax.plot(x,y,c='#23875c',label='ADAM');ax.plot(px,py,c='#2878bb',ls='--',label='Vật động')
        minimum=min(rows,key=lambda r:float(r['clearance_m']));yaw=float(minimum['yaw']);c,s=math.cos(yaw),math.sin(yaw);rx,ry=float(minimum['x']),float(minimum['y'])
        ax.add_patch(Polygon([(rx+c*u-s*v,ry+s*u+c*v) for u,v in [(-.27,-.26),(.27,-.26),(.27,.26),(-.27,.26)]],fc='none',ec='#b62323',lw=1.3))
        ax.add_patch(Circle((float(minimum['proxy_x']),float(minimum['proxy_y'])),.22,fc='none',ec='#2878bb',lw=1.3))
        ax.set_aspect('equal');ax.set_title(case['run']+' · '+LABEL[case['case']],fontweight='bold');ax.set_xlabel('X world (m)');ax.set_ylabel('Y world (m)');ax.legend(fontsize=8,loc='upper right');ax.grid(alpha=.15)
        ax=axes[line,1];ax.plot(t,[100*float(r['clearance_m']) for r in rows],c='#b35420');ax.axhline(10,c='#b62323',ls='--',label='Mục tiêu ≥10 cm');ax.set_ylim(bottom=min(0,100*float(minimum['clearance_m'])-2));ax.set_title('Khoảng hở footprint - vật động');ax.set_xlabel('Giây mô phỏng từ đầu lượt');ax.set_ylabel('cm');ax.legend(fontsize=8);ax.grid(alpha=.2)
        ax=axes[line,2];ax.plot(t,[float(r['speed_mps']) if r['speed_mps'] else math.nan for r in rows],c='#23875c',label='Vận tốc EKF')
        states=json.loads((root/'speed_guard_states.json').read_text());states=[v for v in states if start<=v['sim_s']<=float(rows[-1]['sim_s'])]
        if states:ax.step([v['sim_s']-start for v in states],[v['limit_mps'] or .6 for v in states],where='post',c='#7853a1',ls='--',label='Trần tốc độ¹')
        ax.set_ylim(-.01,.65);ax.set_title('Giảm tốc / nhường / đi tiếp');ax.set_xlabel('Giây mô phỏng từ đầu lượt');ax.set_ylabel('m/s');ax.grid(alpha=.2);ax.legend(fontsize=8)
    fig.suptitle('ADAM · Kiểm thử vật cản động trong Gazebo Harmonic',fontweight='bold',fontsize=17,y=1.005)
    fig.text(.01,-.012,'¹ SpeedLimit=0 (không áp trần riêng) được vẽ ở 0,60 m/s. Footprint bảo thủ: 0,54 × 0,52 m. Vật động: trụ bán kính 0,22 m. Ground truth chỉ dùng đo kiểm.',fontsize=9)
    fig.tight_layout();fig.savefig(DOC/'dynamic_results.png',dpi=140,bbox_inches='tight');plt.close(fig)


def main():
    cases=load();assert cases
    summary=[];md=['| Lượt / ca | Kết quả | Hở nhỏ nhất (cm) | Scan xử lý | ΔX (cm) | ΔY (cm) | Δyaw (°) | Contact bước |','|---|---|---:|---:|---:|---:|---:|---:|']
    errors=['| Lượt / đích | X đặt | X thực | ΔX | Y đặt | Y thực | ΔY | Yaw đặt (°) | Yaw thực (°) | Δyaw (°) |','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for c in cases:
        m=c['metrics'];goal=c['goal'];key=c['run']+'/'+c['case']
        passed=c['status']=='PASS' and c.get('home',{}).get('axis_15_pass') is True and c['scene_unchanged']
        row={'run':c['run'],'case':c['case'],'status':'PASS' if passed else 'FAIL','min_clearance_cm':100*m['min_conservative_footprint_clearance_m'],'stationary_near_obstacle_sim_s':m['stationary_near_obstacle_sim_s'],'scan_processing_fraction':m.get('scan_tf_processing_fraction'),'robot_contact_steps':m.get('robot_contact_steps'),**{k:goal[k] for k in ['target_x_cm','target_y_cm','actual_x_cm','actual_y_cm','dx_cm','dy_cm','xy_cm','yaw_error_deg']},'home_dx_cm':c['home']['dx_cm'],'home_dy_cm':c['home']['dy_cm'],'session':c['session']};summary.append(row)
        fraction=m.get('scan_tf_processing_fraction') or 0
        md.append(f"| {key} | {row['status']} | {row['min_clearance_cm']:.2f} | {100*fraction:.1f}% | {goal['dx_cm']:+.2f} | {goal['dy_cm']:+.2f} | {goal['yaw_error_deg']:+.2f} | {m.get('robot_contact_steps',0)} |")
        for kind,rec in [('Đích',goal),('Home',c['home'])]:
            errors.append(f"| {key} / {kind} | {rec['target_x_cm']:.2f} | {rec['actual_x_cm']:.2f} | {rec['dx_cm']:+.2f} | {rec['target_y_cm']:.2f} | {rec['actual_y_cm']:.2f} | {rec['dy_cm']:+.2f} | {rec['target_yaw_deg']:.2f} | {rec['actual_yaw_deg']:.2f} | {rec['yaw_error_deg']:+.2f} |")
    with (DOC/'summary.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
    report='''# Vật cản động ADAM - báo cáo kiểm thử

## Cấu hình được kiểm tra

- Gazebo Harmonic, ROS2 Jazzy; map/world hiện tại giữ nguyên. 10 khối tĩnh được đối chiếu trước/sau mỗi run; không xóa để làm bài thử dễ hơn. Không chạy SLAM cùng AMCL.
- Model người dạng trụ có visual + collision (R=0,22 m, cao thân 0,90 m); plugin Gazebo cập nhật vị trí liên tục theo simTime. Đây là proxy có kịch bản, không phải người có hành vi tự tránh robot. Không chỉ dùng animation không có collision.
- LiDAR → ghép TF đúng stamp (hàng đợi tối đa0,35s) → cụm bề mặt cong / fit bán kính proxy / đối chiếu map tĩnh → xác nhận vận tốc trong odom. Không có vị trí Gazebo trong guard hoặc controller. Ground truth chỉ dùng đo sai số, khoảng hở và chọn thời điểm phát kịch bản crossing.
- Khi quỹ đạo vật có thể quét qua vị trí robot: giới hạn sớm qua Nav2 SpeedLimit (0,001 m/s tương đương gần dừng; 0 có nghĩa không giới hạn). Khi cắt ngang: có thể giới hạn0,08m/s; tiếp cận khác0,30m/s. Giữ tốc độ đường trống tối đa0,60m/s. Tốc độ thấp khi nhường là chủ ý.
- RPP/căn giữa hành lang vẫn dùng bình thường và khi tới gần đích; MPPI được chọn tạm khi có vật chuyển động trước mặt. Forecast trong costmap riêng, horizon2,5s, TTL0,6s. Sau khi vật dừng, giữ thêm8cm đệm quanh thân còn được scan quan sát; không dùng bộ hẹn giờ cố định để quên vật vẫn còn đó. Không xóa dữ liệu raw obstacle_layer hoặc sửa scan để tạo đường trống.
- AMCL bật likelihood_field_prob + beamskip, 120 beams; không bù bằng ground truth. Nav2 vẫn giữ footprint/collision checking, velocity smoother, collision monitor. Nếu đường gần đích dài đột ngột gấp2, BT nhường tối đa8s trước khi đi vòng; bộ giám sát không tiến triển0,20m/20s tựHome giữ nguyên.
- Home hoàn thành → đứng yên → reset local/global costmap → scan/full grids mới trước khi nhận đích mới, như phiên trước.

## So sánh trước và sau chỉnh vùng đệm

run10 dùng cấu hình trước: halo theo thời gian6s; run11 dùng cấu hình cuối: halo còn hiệu lực khi bề mặt thân vẫn được scan quan sát. Hai ca hành lang Bắc được lặp lại để kiểm tra; ca ban công là ca cần cải thiện. Trạng thái của run10 được giữ nguyên, không gộp nó vào tỷ lệ đạt của cấu hình cuối.

PASS yêu cầu: đích Nav2 SUCCEEDED, |ΔX| và |ΔY| <15cm, hở footprint tới vật động ≥10cm, contact vật lý0, có scan/costmap nhận vật, xử lý ≥80%scan; Home sau đó SUCCEEDED và sai số từng trục <15cm. Không coi SUCCEEDED riêng lẻ là đủ.

'''+ '\n'.join(md)+'''

Khoảng hở tính giữa footprint bảo thủ0,54×0,52m và hình trụR0,22m. XY/yaw robot được nội suy về stamp của proxy trước khi đo; CSV ghi khoảng thời gian nội suy. ContactSensorData đọc từ collision sau từng bước physics và đếm tích lũy, nên không bỏ qua contact ngắn giữa hai mẫu20Hz. Số contact này chỉ kiểm tra với proxy, không phải cảm biến contact trên mọi phần của robot/tường.

## Tọa độ đặt và thực tế

XYZ tính bằng cm, yaw độ, Δ=thực tế−đặt; góc chênh ngắn nhất. Mọi goal Z đặt0; Z thực đo giữ nguyên trong results.csv, không suy ra từ Nav2 2D.

'''+ '\n'.join(errors)+'''

## Bài thử

1. Ngược chiều: proxy từ(3,20;11,025) tới(7,00;11,025), khoảng0,30m/s. Robot từ Home tới X03.02A; nhường rồi đi tiếp.
2. Đi ngang: x=5,75m, y=11,95→10,10 trong4,7s, khoảng0,394m/s; phát khi robot tới X≤7,10m. Đi tới X03.02A rồi Home.
3. Ban công: robot tới(10,20;−14,00), đích(6,90;−14,00). Proxy x=8,00, từy−14,40 giữ2s, chuyển tới−14,00 trong1,2s, giữ3s rồi về−14,40 trong1,2s. Hành lang rộng1,35m. Các điểm setup này là đích test tạm của runner, không sửa registry phòng.

Mỗi run/case chứa scenario.json, proxy.sdf, trajectory.csv, planned_paths.json, speed_guard_states.json, collision_monitor_states.json, metrics.json và result.json. Các session/results.csv, events.jsonl, trajectory.jsonl giữ toàn bộ goal/setup/Home, gồm cả canceled/failed.

## Các lượt thất bại được giữ lại

- run01: RPP phản ứng muộn, footprint chồng lên proxy. Contact sensor lúc này chưa sẵn sàng, không kết luận từ contact0.
- run02: crossing hở32,9cm nhưng ΔX đích17,67cm; chưa đạt chuẩn15cm, dù status bản thử cũ ghi PASS cho riêng tránh cản.
- run03/04: ngược chiều chưa tránh kịp; ban công từng chọn đường vòng và timeout.
- run05: Gazebo giữ cache tên plugin cũ; không chạy được kịch bản, là lỗi hạ tầng.
- run06: khoảng hở đạt nhưng căn góc cuối chưa hoàn tất, kích hoạt tựHome.
- run07: lặp lại phát hiện contact thật. Đã dừng và gỡ proxy; không dùng làm kết quả đạt. SIGINT cũ gây ROS shutdown trước khi cleanup, runner hiện dùng cancel action trước shutdown.
- run08: nhường an toàn nhưng không tiếp tục kịp, tựHome sau20s.
- run09: một số ca bỏ nhiều scan vì TF đến trễ, cụm mặt tường bị nhận nhầm; ban công hoàn thành không contact nhưng chỉ hở5,9cm. Các lỗi này dẫn tới hàng đợi TF, lọc map, xác nhận track qua mất1frame và halo sau dừng. Run09 đổi cấu hình trong lúc phát triển nên không trộn vào thống kê cấu hình cuối.

## Kiểm tra và giới hạn

- Build adam_bringup/adam_dynamic_obstacles/adam_corridor_controller và CTest trong final_build.log/final_tests.log. Unit kiểm tra quỹ đạo, giới hạn tốc độ, pause/loop không teleport, mất track ngắn, loại tường, góc/đơn vị/Home cancel; test layer kiểm tra forecast hết hạn không xóa ô quan sát độc lập.
- Prototype tracker ưu tiên proxy trụ/bề mặt cong; chưa phải bộ nhận dạng hay dự đoán mọi người/xe/hình dạng động. Vật khác vẫn được raw LiDAR/costmap/collision monitor quan sát, nhưng chưa được kiểm chứng cùng cơ chế dự báo này.
- Chỉ báo cáo những tốc độ/lộ trình trên, không bảo đảm mọi pha giao cắt hoặc vật lao vào robot đang đứng. Chưa chạy phần cứng, chưa kiểm thử nhiều người đồng thời, chưa lặp full10phòng sau thay đổi này.
- Giữ toàn bộ failure; không tắt va chạm, không teleport hoặc đặt lại định vị robot để đạt đích. Kiểm tra frame và pose nguồn vẫn giữ như dashboard trước.

Tham khảo API chính thức: [Gazebo Model.SetWorldPoseCmd](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1Model.html), [Nav2 MPPI](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/controller_plugins/mppi_controller/configuring_mppic/), [Collision Monitor](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/core_servers/collision_monitor/configuring_collision_monitor_node/).
'''
    (DOC/'REPORT.md').write_text(report)
    final_run='run11' if any(c['run']=='run11' for c in cases) else 'run10'
    final_rows=[c for c in summary if c['run']==final_run]
    (DOC/'final_summary.json').write_text(json.dumps({'comparisons':summary,'final_run':final_run,'final_encounters':final_rows,'final_all_pass':len(final_rows)==3 and all(c['status']=='PASS' for c in final_rows)},ensure_ascii=False,indent=2)+'\n')
    plots([c for c in cases if c['run']==final_run])
    print('Created REPORT.md, summary.csv, final_summary.json and dynamic_results.png')

if __name__=='__main__':main()
