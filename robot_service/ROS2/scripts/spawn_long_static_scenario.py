#!/usr/bin/env python3
"""Create the measured long-route static boxes without replacing the world."""
import argparse
import json
from pathlib import Path
from gz.transport13 import Node
from gz.msgs10.empty_pb2 import Empty
from gz.msgs10.entity_factory_pb2 import EntityFactory
from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.scene_pb2 import Scene
from long_route_scenario import scenario,validate,sdf


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',action='store_true');p.add_argument('--output-dir',type=Path,required=True);args=p.parse_args()
    if not args.run:p.error('--run required to create simulation entities')
    root=args.output_dir;root.mkdir(parents=True,exist_ok=True);data=validate(scenario())
    transport=Node()
    ok,scene=transport.request('/world/'+data['world']+'/scene/info',Empty(),Empty,Scene,3000)
    if not ok:raise RuntimeError('Gazebo scene service unavailable in selected partition')
    existing={m.name for m in scene.model}
    if data['robot'] not in existing:raise RuntimeError('ADAM is not present in the selected Gazebo partition')
    (root/'models_before.json').write_text(json.dumps(sorted(existing),indent=2)+'\n');results=[]
    for o in data['obstacles']:
        text=sdf(o);(root/(o['name']+'.sdf')).write_text(text)
        if o['name'] in existing:results.append({'name':o['name'],'status':'existing'});continue
        ok,reply=transport.request('/world/'+data['world']+'/create',
            EntityFactory(sdf=text,allow_renaming=False),EntityFactory,Boolean,4000)
        if not ok or not reply.data:raise RuntimeError('Create failed: '+o['name'])
        results.append({'name':o['name'],'status':'created'})
    (root/'scenario.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');(root/'spawn.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results,indent=2))


if __name__=='__main__':main()
