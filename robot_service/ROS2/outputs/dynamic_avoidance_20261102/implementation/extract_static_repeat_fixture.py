import json,math,sys
from pathlib import Path
sys.path.insert(0,'/home/tinle/DATN/robot_service/ROS2/scripts')
from dynamic_speed_guard import clusters,rectangular_corner,leg_surfaces
root=Path('/home/tinle/DATN/robot_service/ROS2/outputs/dynamic_avoidance_20261102')
data=json.loads((root/'live/static_scan_capture.json').read_text());frames=[]
for f in data['frames']:
 if not 1075.0<=f['sim_s']<=1076.1:continue
 part=[];last=None;parts=[]
 for point in f['points']+[None]:
  if point is None or(last is not None and math.dist(point,last)>.16):
   if len(part)>=3 and any(5.6<x<6.5 and -.9<y<-.4 for x,y in part):parts.append(part)
   part=[]
  if point is not None:part.append(point)
  last=point
 for raw in parts:
  centers=clusters(raw,f['origin'])
  part=raw if len(raw)<=40 else [raw[round(i*(len(raw)-1)/39)]for i in range(40)]
  legs=leg_surfaces(part,f['origin']);supports=[]
  for c in legs:
   supports.append([i for i,p in enumerate(part) if abs(math.dist(p,c)-.067)<.018 and(p[0]-c[0])*(f['origin'][0]-c[0])+(p[1]-c[1])*(f['origin'][1]-c[1])>-.001])
  frames.append({'sim_s':f['sim_s'],'origin':f['origin'],'points':raw,'raw_count':len(raw),'bounded_count':len(part),'rectangular_corner':rectangular_corner(part),'false_leg_centers':legs,'false_body_centers':centers,'leg_support_indices_bounded':supports,'support_union_count':len(set(i for s in supports for i in s))})
fixture={'source':'static_scan_capture.json','frame':'odom','physical_object':{'kind':'static rectangular box','center_world':[2.,11.025],'size_xy_m':[.4,.32]},'note':'Isolated contiguous raw scan group; points preserve scan order. clusters bounds group to40 exactly as production. false outputs document current defect, not desired regression expectation. No map filtering or whole-scene replay. Support indices evaluated against 40-point bounded group; raw points retained.','desired_behavior':'Do not confirm static rectangular facets as moving person; keep raw obstacle occupancy and pedestrian fixtures.','exact_failure_stamp':1076.1,'recorded_track_at_failure':[6.069365185229826,-.6252848896949534,-.09913246828621955,-.11568035481744884,8.0],'frames':frames}
(root/'implementation/static_repeat_fixture.json').write_text(json.dumps(fixture,indent=2))
print('frames',len(frames),'rawpoints',sum(len(f['points'])for f in frames),'bytes',(root/'implementation/static_repeat_fixture.json').stat().st_size)
