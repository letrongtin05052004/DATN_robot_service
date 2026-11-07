#!/usr/bin/env python3
"""Spawn or remove the small static obstacle in Gazebo."""
import sys, json
from gz.transport13 import Node
from gz.msgs10.entity_factory_pb2 import EntityFactory
from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.entity_pb2 import Entity
from gz.msgs10.scene_pb2 import Scene
from gz.msgs10.empty_pb2 import Empty

WORLD = "iuh_x03_world"
NAME = "adam_small_static_test_20261030"
BOX_SDF = f"""<?xml version="1.0"?><sdf version="1.9"><model name="{NAME}"><static>true</static>
<pose>2 11.025 0.3 0 0 0</pose><link name="box">
<collision name="collision"><geometry><box><size>0.4 0.32 0.6</size></box></geometry></collision>
<visual name="visual"><geometry><box><size>0.4 0.32 0.6</size></box></geometry><material>
<ambient>1 0.3 0.02 1</ambient><diffuse>1 0.3 0.02 1</diffuse></material></visual></link></model></sdf>"""

def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("spawn", "remove", "status"):
        print("Usage: obstacle_control.py [spawn|remove|status]")
        sys.exit(1)
    
    op = sys.argv[1]
    transport = Node()
    
    ok, scene = transport.request(f"/world/{WORLD}/scene/info", Empty(), Empty, Scene, 3000)
    if not ok:
        print(json.dumps({"error": "scene service unavailable"}))
        sys.exit(1)
    
    existing = {m.name for m in scene.model}
    
    if op == "status":
        print(json.dumps({"present": NAME in existing, "name": NAME}))
        return
        
    if op == "spawn":
        if NAME in existing:
            print(json.dumps({"op": "spawn", "name": NAME, "ack": True, "note": "already_present"}))
            return
        ok, reply = transport.request(f"/world/{WORLD}/create",
            EntityFactory(sdf=BOX_SDF, allow_renaming=False), EntityFactory, Boolean, 4000)
        ack = ok and reply.data
        print(json.dumps({"op": "spawn", "name": NAME, "ack": bool(ack)}))
        if not ack:
            sys.exit(2)
            
    elif op == "remove":
        if NAME not in existing:
            print(json.dumps({"op": "remove", "name": NAME, "ack": True, "note": "not_present"}))
            return
        entity = Entity(name=NAME, type=Entity.MODEL)
        ok, reply = transport.request(f"/world/{WORLD}/remove", entity, Entity, Boolean, 4000)
        ack = ok and reply.data
        print(json.dumps({"op": "remove", "name": NAME, "ack": bool(ack)}))
        if not ack:
            sys.exit(2)

if __name__ == "__main__":
    main()
