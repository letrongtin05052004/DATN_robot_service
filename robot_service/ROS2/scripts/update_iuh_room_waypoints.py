#!/usr/bin/env python3
"""Derive simulation room arrival poses from doors and signs in the current SDF.

Default is read-only. --write updates the existing [x, y, yaw] registry while
retaining room identifiers, Home and balcony. Does not modify the world or map.
"""
import argparse
import copy
import hashlib
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import yaml
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
PACKAGE=ROOT/'src/adam_bringup'
REGISTRY=PACKAGE/'config/iuh_x03_waypoints.yaml'
WORLD=PACKAGE/'worlds/iuh_x03_realistic.sdf'
MAP=PACKAGE/'maps/iuh_x03_measured.yaml'
# Explicit semantic association. A room is never inferred from nearest geometry.
DOORS={
 'giao_vu_khoa':('door_bcn_giao_vu','north'),
 'truong_khoa':('door_bcn_truong_khoa','north'),
 'pho_truong_khoa_a':('door_bcn_pho_a','north'),
 'pho_truong_khoa_b':('door_bcn_pho_b','north'),
 'ptn_nha_may_thong_minh':('door_mid_north_x0307','north'),
 'pth_cad_cam_cae':('door_mid_west_x0308','west'),
 'pth_cnc_1':('door_mid_west_x0309','west'),
 'ptn_co_dien_tu':('door_west_co_dien_tu','west'),
 'ptn_tu_dong_hoa':('door_west_tu_dong_hoa','west'),
 'khi_nen_thuy_luc_1':('door_west_khi_nen','west'),
 'bo_mon_co_dien_tu':('door_west_bm_cdt','west'),
 'ptn_do_luong':('door_east_do_luong','east'),
 'ptn_cnc_2':('door_east_cnc2','east'),
 'ptn_in_3d_edm':('door_east_in_3d','east'),
}


def values(node,path,default=None):
 text=node.findtext(path,default)
 if text is None:raise ValueError('Missing SDF element '+path)
 result=list(map(float,text.split()))
 if not all(math.isfinite(v) for v in result):raise ValueError('Non-finite SDF values')
 return result


def load_building(world):
 model=ET.parse(world).find("world/model[@name='iuh_building_x03']")
 if model is None:raise ValueError('Building model absent')
 if any(abs(v)>1e-9 for v in values(model,'pose','0 0 0 0 0 0')):raise ValueError('Expected identity building pose; transform world/map explicitly before regenerating')
 links={x.get('name'):x for x in model.findall('link')}
 for link in links.values():
  if any(abs(v)>1e-9 for v in values(link,'pose','0 0 0 0 0 0')[3:]):raise ValueError('Rotated source link requires explicit pose composition')
 return links


def arrival(links,door_id,corridor):
 def center(name,axis):return values(links[name],'pose')[axis]
 door=links[door_id];dp=values(door,'pose');size=values(door,'collision/geometry/box/size')
 if corridor=='north':
  x,y=dp[0],(center('wall_north_corr_1',1)+center('wall_mid_north_1',1))/2;normal=1
 elif corridor=='west':
  x,y=(center('wall_west_corr_1',0)+center('wall_mid_west_1',0))/2,dp[1];normal=0
 elif corridor=='east':
  x,y=(center('wall_east_corr_1',0)+center('wall_mid_east',0))/2,dp[1];normal=0
 else:raise ValueError('Unsupported corridor')
 side=1 if (x,y)[normal]>dp[normal] else -1
 sign_id=f'room_sign_{side}';sign=door.find(f"visual[@name='{sign_id}']")
 if sign is None:raise ValueError('Door has no corridor-facing room sign: '+door_id)
 texture=sign.findtext('material/pbr/metal/albedo_map');expected='model://adam_bringup/meshes/iuh_scene/sign_'+door_id[5:]+'.png'
 if texture!=expected:raise ValueError('Wrong sign texture on '+door_id)
 asset=PACKAGE/texture.removeprefix('model://adam_bringup/')
 if not asset.is_file():raise ValueError('Missing sign asset '+str(asset))
 sp=values(sign,'pose');sign_normal=sp[normal]
 if sign_normal*side<=0:raise ValueError('Sign is on opposite side of door')
 yaw=math.atan2(dp[1]-y,dp[0]-x)
 return {'pose':[round(x,6),round(y,6),yaw],'corridor':corridor,'door_link':door_id,
  'door_center_world':dp[:3],'door_width_m':size[1-normal],
  'door_surface_distance_m':round(abs((x,y)[normal]-dp[normal])-size[normal]/2,6),
  'sign_visual':sign_id,'sign_texture':texture,
  'sign_center_world':[round(dp[i]+sp[i],6) for i in range(3)]}


def check_map(entry,map_yaml=MAP):
 config=yaml.safe_load(Path(map_yaml).read_text());res=config['resolution'];ox,oy,rotation=config['origin']
 if abs(rotation)>1e-9:raise ValueError('Rotated map requires explicit coordinate transform')
 image=Path(config['image']);image=image if image.is_absolute() else Path(map_yaml).parent/image
 grid=Image.open(image).convert('L');w,h=grid.size;x,y,a=entry['pose']
 # Check the entire padded footprint, including an extra 15 cm position margin.
 hx,hy=.27+.15,.26+.15;c,s=math.cos(a),math.sin(a)
 for i in range(math.ceil(2*hx/(res/2))+1):
  for j in range(math.ceil(2*hy/(res/2))+1):
   lx=-hx+min(2*hx,i*res/2);ly=-hy+min(2*hy,j*res/2)
   wx,wy=x+c*lx-s*ly,y+s*lx+c*ly;ix=math.floor((wx-ox)/res);iy=math.floor((wy-oy)/res)
   if not (0<=ix<w and 0<=iy<h) or grid.getpixel((ix,h-1-iy))<250:raise ValueError('Footprint/margin not in known free map: '+str(entry['pose']))
 return image


def generate(old,world=WORLD,map_yaml=MAP):
 links=load_building(world);data=copy.deepcopy(old);wps=data['waypoints']
 if set(wps)!=(set(DOORS)|{'home','hanh_lang_nam'}):raise ValueError('Room registry changed; review explicit door associations')
 for key,(door,corridor) in DOORS.items():
  entry=arrival(links,door,corridor);check_map(entry,map_yaml)
  wps[key]={'name':wps[key]['name'],**entry}
 alternate=arrival(links,'door_mid_west_x0307','west');check_map(alternate,map_yaml)
 wps['ptn_nha_may_thong_minh']['alternate_entrances']={'west':alternate}
 image=check_map(wps['home'],map_yaml);check_map(wps['hanh_lang_nam'],map_yaml)
 data={'schema_version':2,'frame_id':'map','map_id':Path(map_yaml).stem,'world_id':'iuh_x03_world',
  'units':{'position':'m','yaw':'rad'},'arrival_policy':'corridor_center_aligned_with_door_facing_room',
  'source_world':Path(world).name,'source_world_sha256':hashlib.sha256(Path(world).read_bytes()).hexdigest(),
  'source_map_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),'waypoints':wps}
 return data


def entrances(data):
 for key,entry in data['waypoints'].items():
  if 'door_link' not in entry:continue
  yield key,'primary',entry
  for name,alternate in entry.get('alternate_entrances',{}).items():yield key,name,alternate


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--write',action='store_true');args=p.parse_args()
 data=generate(yaml.safe_load(REGISTRY.read_text()))
 if args.write:
  header='# Arrival poses derived from the CURRENT simulated doors/signs.\n# pose: [x metres, y metres, yaw radians], frame map / measured geometry map.\n# Home and balcony retained; room poses stay in the corridor and face the sign.\n'
  REGISTRY.write_text(header+yaml.safe_dump(data,allow_unicode=True,sort_keys=False))
 for key,name,e in entrances(data):print(key,name,e['door_link'],e['pose'],'surface_distance_m',e['door_surface_distance_m'])
 print('Checked 14 rooms / 15 entrances; '+('registry written' if args.write else 'read-only, pass --write to save'))

if __name__=='__main__':main()
