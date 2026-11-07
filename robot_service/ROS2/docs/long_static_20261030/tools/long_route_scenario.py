"""Measured-world long-route test layout; all coordinates in metres/radians."""
import math

HOME={'x':8.,'y':10.5,'z':0.,'roll':0.,'pitch':0.,'yaw':math.pi}


def scenario():
    obstacles=[]
    for name,corridor,x,y,yaw,reuse in [
        ('adam_small_static_test_20261030','north',2.,11.025,0.,True),
        ('adam_long_north_02','north',-6.,11.025,0.,False),
        ('adam_long_west_01','west',-11.45,5.,math.pi/2,False),
        ('adam_long_west_02','west',-11.45,-7.,math.pi/2,False),
        ('adam_long_south_01','south',-6.,-14.45,0.,False),
        ('adam_long_south_02','south',6.,-14.45,0.,False),
        ('adam_long_east_01','east',11.45,-6.,math.pi/2,False),
        ('adam_long_east_02','east',11.45,5.,math.pi/2,False)]:
        obstacles.append({'name':name,'corridor':corridor,'x':x,'y':y,'z':.3,'yaw':yaw,'size':[.4,.32,.6],'reuse_existing':reuse})
    checkpoints=[]
    for name,x,y,yaw in [('P01_North',-2.,11.025,math.pi),('P02_NW',-11.035,11.025,math.pi),
        ('P03_West',-11.035,0.,-math.pi/2),('P04_SW',-11.035,-14.,-math.pi/2),
        ('P05_South',0.,-14.,0.),('P06_SE',11.035,-14.,0.),('P07_East',11.035,0.,math.pi/2),
        ('P08_NE',11.035,11.025,math.pi/2),('P09_HomeApproach',8.,11.025,math.pi),('P10_Home',8.,10.5,math.pi)]:
        checkpoints.append({'name':name,'x':x,'y':y,'z':0.,'roll':0.,'pitch':0.,'yaw':yaw})
    return {'world':'iuh_x03_world','robot':'adam_robot','map':'iuh_x03_measured.yaml',
        'home':HOME,'obstacles':obstacles,'checkpoints':checkpoints,
        'nominal_waypoint_distance_m':sum(math.hypot(b['x']-a['x'],b['y']-a['y']) for a,b in zip([HOME]+checkpoints,checkpoints))}


def obstacle_polygon(obstacle):
    c,s=math.cos(obstacle['yaw']),math.sin(obstacle['yaw']);hx,hy=obstacle['size'][0]/2,obstacle['size'][1]/2
    return [(obstacle['x']+c*x-s*y,obstacle['y']+s*x+c*y) for x,y in [(-hx,-hy),(hx,-hy),(hx,hy),(-hx,hy)]]


def validate(data):
    bounds={'north':(9.825,12.225),'south':(-14.675,-13.325),'west':(-11.995,-10.075),'east':(10.075,11.995)}
    for o in data['obstacles']:
        poly=obstacle_polygon(o);axis=1 if o['corridor'] in ['north','south'] else 0
        lo,hi=bounds[o['corridor']];a,b=min(p[axis] for p in poly),max(p[axis] for p in poly)
        assert lo<=a<b<=hi,(o['name'],'outside free aisle')
        o['largest_side_gap_m']=max(a-lo,hi-b)
        assert o['largest_side_gap_m']>.52+.2,(o['name'],'insufficient passage')
    return data


def sdf(o):
    sx,sy,sz=o['size']
    return f'''<?xml version="1.0"?><sdf version="1.9"><model name="{o['name']}"><static>true</static>
<pose>{o['x']} {o['y']} {o['z']} 0 0 {o['yaw']}</pose><link name="box">
<collision name="collision"><geometry><box><size>{sx} {sy} {sz}</size></box></geometry></collision>
<visual name="visual"><geometry><box><size>{sx} {sy} {sz}</size></box></geometry><material>
<ambient>1 .3 .02 1</ambient><diffuse>1 .3 .02 1</diffuse></material></visual></link></model></sdf>'''
