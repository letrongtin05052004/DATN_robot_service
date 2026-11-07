#!/usr/bin/env python3
"""Generate native OBJ lettering and a wall/floor landmark from the Home registry."""
from pathlib import Path
import math,yaml
ROOT=Path(__file__).resolve().parents[1]
FONT={
'H':['10001','10001','10001','11111','10001','10001','10001'],
'O':['01110','10001','10001','10001','10001','10001','01110'],
'M':['10001','11011','10101','10101','10001','10001','10001'],
'E':['11111','10000','10000','11110','10000','10000','11111'],
'R':['11110','10001','10001','11110','10100','10010','10001'],
'B':['11110','10001','10001','11110','10001','10001','11110'],
'T':['11111','00100','00100','00100','00100','00100','00100']}

def text_obj():
    verts=[];faces=[]
    def box(x,y,z,sx,sy,sz):
        base=len(verts)+1
        verts.extend([(x+dx*sx,y+dy*sy,z+dz*sz) for dx,dy,dz in [(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]])
        faces.extend([[base+i for i in f] for f in [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]])
    for text,unit,bottom in [('HOME',.041,1.31),('ROBOT',.034,1.00)]:
        left=-(len(text)*6-1)*unit/2
        for n,ch in enumerate(text):
            for row,line in enumerate(FONT[ch]):
                for col,bit in enumerate(line):
                    if bit=='1':box(-left-(n*6+col)*unit-unit*.94,-.671,bottom+(6-row)*unit,unit*.94,.004,unit*.94)
    return '# Authored HOME ROBOT block lettering, metres\n'+'\n'.join('v %.6f %.6f %.6f'%v for v in verts)+'\n'+'\n'.join('f '+' '.join(map(str,f)) for f in faces)+'\n'

def material(color,emissive=False):
    return f'<material><ambient>{color}</ambient><diffuse>{color}</diffuse>'+ (f'<emissive>{color}</emissive>' if emissive else '')+'</material>'

def model_sdf(x,y,yaw):
    # Local wall face y=-.675; collision remains embedded in the existing wall.
    def box(name,pose,size,color):
        return f'<visual name="{name}"><pose>{pose}</pose><geometry><box><size>{size}</size></box></geometry>{material(color)}</visual>'
    visuals=box('home_wall_panel','0 -.695 .85 0 0 0','1.20 .04 1.70','.025 .13 .17 1')
    visuals+=box('sign_face','0 -.673 1.29 0 0 0','1.10 .002 .72','.02 .29 .26 1')
    visuals+=box('top_accent','0 -.670 1.68 0 0 0','1.2 .006 .04','.1 .95 .65 1')
    # Thin floor ring, no collision, leaves the actual Home centre visible.
    for i in range(48):
        a=2*math.pi*i/48
        visuals+=box(f'home_ring_{i}',f'{.44*math.cos(a)} {.44*math.sin(a)} .005 0 0 {a+math.pi/2}',f'{2*.44*math.sin(math.pi/48)*1.05} .025 .006','.05 .95 .60 1')
    visuals+=box('home_heading_shaft',f'0 0 .009 0 0 {yaw}','.50 .045 .006','1 1 1 1')
    for sign in [-1,1]:
        angle=yaw+sign*math.pi/4
        cx=.25*math.cos(yaw)-.08*math.cos(angle);cy=.25*math.sin(yaw)-.08*math.sin(angle)
        visuals+=box('home_arrow_'+str(sign),f'{cx} {cy} .009 0 0 {angle}','.18 .045 .006','1 1 1 1')
    visuals+=f'<visual name="HOME_ROBOT_letters"><geometry><mesh><uri>model://adam_bringup/meshes/home_robot_label.obj</uri></mesh></geometry>{material("1 1 1 1",True)}</visual>'
    return f'''<sdf version="1.9"><model name="adam_home_robot_landmark"><static>true</static><pose>{x} {y} 0 0 0 0</pose><link name="home_wall_and_landing">
<collision name="wall_panel_embedded"><pose>0 -.695 .85 0 0 0</pose><geometry><box><size>1.20 .04 1.70</size></box></geometry></collision>
{visuals}</link></model></sdf>'''

def main():
    pkg=ROOT/'src/adam_bringup';home=yaml.safe_load((pkg/'config/iuh_x03_waypoints.yaml').read_text())['waypoints']['home']['pose']
    model=pkg/'models/home_robot';model.mkdir(parents=True,exist_ok=True)
    (pkg/'meshes/home_robot_label.obj').write_text(text_obj());(model/'model.sdf').write_text(model_sdf(*home))
    (model/'model.config').write_text('<?xml version="1.0"?><model><name>HOME ROBOT</name><version>1.0</version><sdf version="1.9">model.sdf</sdf><description>Home wall panel and landing marker; no new corridor obstruction.</description></model>\n')
    print('Generated HOME ROBOT landmark at',home)
if __name__=='__main__':main()
