import json,math,sys
from pathlib import Path
root=Path('/home/tinle/DATN/robot_service/ROS2');source=(root/'scripts/dynamic_speed_guard.py').read_text()
box=json.loads((root/'outputs/dynamic_avoidance_20261102/implementation/static_repeat_fixture.json').read_text())['frames'];legs=json.loads((root/'tests/fixtures/pedestrian_leg_scans.json').read_text())
insert='''                    mx=sum(p[0] for p in pts)/len(pts);my=sum(p[1] for p in pts)/len(pts)
                    xx=sum((p[0]-mx)**2 for p in pts)/len(pts);yy=sum((p[1]-my)**2 for p in pts)/len(pts);xy=sum((p[0]-mx)*(p[1]-my) for p in pts)/len(pts)
                    line_mse=max(0.,(xx+yy-math.hypot(xx-yy,2*xy))/2)
                    circle_mse=sum((math.dist(p,(x,y))-radius)**2 for p in pts)/len(pts)
                    if circle_mse>=RATIO*line_mse:continue
'''
results=[]
for ratio in [None,1.,.75,.5,.25]:
 s=source if ratio is None else source.replace('                    if residual>.009:continue\n','                    if residual>.009:continue\n'+insert.replace('RATIO',str(ratio)))
 ns={'__name__':'candidate'};exec(compile(s,'candidate','exec'),ns)
 b=[len(ns['clusters'](f['points'],f['origin']))for f in box]
 l=[len(ns['clusters'](f['points']))for f in legs]
 results.append({'ratio':ratio,'box_outputs':b,'leg_outputs':l})
print(json.dumps(results,indent=2));(root/'outputs/dynamic_avoidance_20261102/implementation/leg_model_experiment.json').write_text(json.dumps(results,indent=2))
