#!/usr/bin/env python3
"""Geometry/semantic invariants for simulation room arrivals."""
import copy,math,sys,tempfile,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
import yaml
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from update_iuh_room_waypoints import generate,load_building,entrances,check_map,REGISTRY,WORLD,DOORS

class RoomArrivals(unittest.TestCase):
 def setUp(self):self.registry=yaml.safe_load(REGISTRY.read_text())
 def test_all_doors_signed_and_facing(self):
  entries=list(entrances(self.registry));links=load_building(WORLD)
  self.assertEqual(len(entries),15)
  self.assertEqual({e['door_link'] for _,_,e in entries},{k for k in links if k.startswith('door_')})
  for key,_,e in entries:
   x,y,yaw=e['pose'];dx,dy,_=e['door_center_world'];cx,cy=dx-x,dy-y
   self.assertAlmostEqual(math.remainder(yaw-math.atan2(cy,cx),2*math.pi),0)
   # Tangential projection is at the center of the corresponding door/sign.
   self.assertAlmostEqual(-math.sin(yaw)*cx+math.cos(yaw)*cy,0)
   self.assertGreater(e['door_surface_distance_m'],.8)
   check_map(e)
 def test_registry_matches_current_source_and_preserves_home(self):
  regenerated=generate(self.registry);self.assertEqual(regenerated,self.registry)
  self.assertEqual(regenerated['waypoints']['home']['pose'],[8.,10.5,3.14159])
  self.assertEqual(regenerated['waypoints']['hanh_lang_nam']['pose'],[0.,-14.,0.])
  self.assertEqual(set(DOORS),set(self.registry['waypoints'])-{'home','hanh_lang_nam'})
 def test_door_move_recomputes_arrival(self):
  with tempfile.TemporaryDirectory() as tmp:
   tree=ET.parse(WORLD);node=tree.find("world/model[@name='iuh_building_x03']/link[@name='door_west_co_dien_tu']/pose");p=list(map(float,node.text.split()));p[1]+=.25;node.text=' '.join(map(str,p));path=Path(tmp)/'world.sdf';tree.write(path)
   moved=generate(self.registry,world=path)['waypoints']['ptn_co_dien_tu']['pose'];self.assertAlmostEqual(moved[1],7.5)
 def test_wrong_sign_and_rotated_model_rejected(self):
  for kind in ['wrong_sign','rotated']:
   with tempfile.TemporaryDirectory() as tmp:
    tree=ET.parse(WORLD);model=tree.find("world/model[@name='iuh_building_x03']")
    if kind=='rotated':model.find('pose').text='0 0 0 0 0 1'
    else:model.find("link[@name='door_bcn_giao_vu']/visual[@name='room_sign_-1']/material/pbr/metal/albedo_map").text='wrong_room.png'
    path=Path(tmp)/'world.sdf';tree.write(path)
    with self.assertRaises(ValueError):generate(self.registry,world=path)
 def test_blocked_arrival_rejected(self):
  e=copy.deepcopy(self.registry['waypoints']['ptn_co_dien_tu']);e['pose']=[0.,0.,0.]
  with self.assertRaises(ValueError):check_map(e)

if __name__=='__main__':unittest.main()
