"""Measured corridor walkable grid and replayable random crowd setup.

Only NPC movement uses this geometry. Robot perception still uses LiDAR/TF.
"""
import json,math,random
from pathlib import Path
from random_static_obstacles import geometry
from pedestrian_model import human_links
ROOT=Path(__file__).resolve().parents[1]
NAMES=tuple(f'adam_dynamic_crowd_{i:02d}' for i in range(1,7))

def make_grid():
    boxes,bounds=geometry();north=bounds['north'];south=bounds['south'];west=bounds['west'];east=bounds['east']
    areas=[(west[0],east[1],*north),(west[0],west[1],south[0],north[1]),(east[0],east[1],south[0],north[1]),(west[0],east[1],*south)]
    obstacles=list(boxes.values())
    for folder in ['20261031_seed31031','20261031_balcony_center','20261031_ptn_co_dien_tu_block']:
        manifest=ROOT/'outputs/manual_static_random'/folder/'scenario.json'
        if not manifest.exists():raise RuntimeError('Missing static fixture manifest: '+str(manifest))
        for ob in json.loads(manifest.read_text())['obstacles']:
            sx,sy,_=ob['size'];obstacles.append([ob['x']-sx/2,ob['x']+sx/2,ob['y']-sy/2,ob['y']+sy/2])
    resolution=.20;ox=-12.;oy=-14.6;width=121;height=135;data=[]
    for j in range(height):
        for i in range(width):
            x=ox+i*resolution;y=oy+j*resolution
            inside=any(a<=x<=b and c<=y<=d for a,b,c,d in areas)
            distance=min(math.hypot(max(a-x,x-b,0),max(c-y,y-d,0)) for a,b,c,d in obstacles)
            data.append('1' if inside and distance>=.50 else '0')
    return {'x':ox,'y':oy,'resolution':resolution,'width':width,'height':height,'data':''.join(data),'static_clearance_at_cell_center_m':.50,'areas':areas}

def free_points(grid):
    return [(grid['x']+(i%grid['width'])*grid['resolution'],grid['y']+(i//grid['width'])*grid['resolution']) for i,c in enumerate(grid['data']) if c=='1']

def crowd(count,seed,robot_xy):
    if isinstance(count,bool) or not 1<=count<=6:raise ValueError('Số người phải từ1đến6')
    if not isinstance(seed,int) or not 0<=seed<=2147483647:raise ValueError('Invalid seed')
    g=make_grid();rng=random.Random(seed);points=free_points(g);rng.shuffle(points);people=[]
    # Spread NPCs among corridor sectors; all subsequent targets chosen online.
    zones=[lambda x,y:y>9.8 and -6<x<5.,lambda x,y:x>10 and y>1,lambda x,y:x<-10 and y<6,lambda x,y:y<-13,lambda x,y:y>9.8,lambda x,y:x>10]
    for i in range(count):
        candidates=[p for p in points if zones[i](*p)]
        candidates+=points
        p=next((p for p in candidates if math.dist(p,robot_xy)>=2.5 and all(math.dist(p,a['xy'])>=2. for a in people)),None)
        if p is None:raise RuntimeError('Không đủ vị trí đặt người an toàn')
        people.append({'name':NAMES[i],'xy':list(p),'seed':rng.randrange(2147483647),'color_index':i})
    return {'mode':'random_online','seed':seed,'count':count,'radius_m':.25,'height_m':1.74,'speed_range_mps':[.25,.50],'people':people,'grid':g}

def model_sdf(person,grid):
    from ament_index_python.packages import get_package_prefix
    lib=Path(get_package_prefix('adam_dynamic_obstacles'))/'lib/libadam_dynamic_wander_v6.so'
    if not lib.exists():raise RuntimeError('Build adam_dynamic_obstacles first')
    if person['name'] not in NAMES:raise ValueError('Unowned crowd name')
    body,limbs=human_links();colors=['.04 .28 .68 1','.70 .20 .08 1','.14 .48 .24 1','.55 .18 .60 1','.65 .45 .06 1','.05 .55 .62 1'];body=body.replace('.04 .28 .68 1',colors[person['color_index']%6]);limbs=limbs.replace('.04 .28 .68 1',colors[person['color_index']%6]);x,y=person['xy']
    grid_xml=''.join(f'<grid_{k}>{grid[k]}</grid_{k}>' for k in ['x','y','resolution','width','height','data'])
    return f'''<sdf version="1.9"><model name="{person['name']}"><static>true</static><pose>{x} {y} 0 0 0 0</pose>
<link name="body"><collision name="body_collision"><pose>0 0 .87 0 0 0</pose><geometry><cylinder><radius>.25</radius><length>1.74</length></cylinder></geometry></collision>{body}</link>{limbs}
<plugin filename="{lib}" name="adam_dynamic_obstacles::WanderV6"><seed>{person['seed']}</seed>{grid_xml}</plugin></model></sdf>'''


def fresh_robot():
    from gz.transport13 import Node
    from gz.msgs10.pose_v_pb2 import Pose_V
    import time
    rows=[];gz=Node()
    def cb(m):
        for p in m.pose:
            if p.name=='adam_robot':rows.append((time.monotonic(),p.position.x,p.position.y))
    topic='/world/iuh_x03_world/dynamic_pose/info';gz.subscribe(Pose_V,topic,cb)
    try:time.sleep(1.2)
    finally:gz.unsubscribe(topic)
    if len(rows)<5 or time.monotonic()-rows[-1][0]>.5:raise RuntimeError('Chưa có vị trí ADAM mới')
    recent=[r for r in rows if rows[-1][0]-r[0]<.8]
    if max(math.dist(r[1:],rows[-1][1:]) for r in recent)>.01:raise RuntimeError('Dừng ADAM trước khi tạo/đổi nhóm người')
    return rows[-1][1:]
