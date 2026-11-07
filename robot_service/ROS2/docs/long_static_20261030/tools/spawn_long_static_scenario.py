#!/usr/bin/env python3
"""Create the measured long-route static boxes without replacing the world."""
import argparse
import json
from pathlib import Path
import subprocess
from google.protobuf import text_format
from gz.msgs10.scene_pb2 import Scene
from long_route_scenario import scenario,validate,sdf


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',action='store_true');p.add_argument('--output-dir',type=Path,required=True);args=p.parse_args()
    if not args.run:p.error('--run required to create simulation entities')
    root=args.output_dir;root.mkdir(parents=True,exist_ok=True);data=validate(scenario())
    base=['gz','service','--reqtype','gz.msgs.Empty','--reptype','gz.msgs.Scene','--timeout','3000','--req','']
    reply=subprocess.run(base+['-s','/world/'+data['world']+'/scene/info'],capture_output=True,text=True)
    scene=Scene();text_format.Parse(reply.stdout,scene);existing={m.name for m in scene.model}
    if data['robot'] not in existing:raise RuntimeError('ADAM is not present in the selected Gazebo partition')
    (root/'models_before.json').write_text(json.dumps(sorted(existing),indent=2)+'\n');results=[]
    for o in data['obstacles']:
        text=sdf(o);(root/(o['name']+'.sdf')).write_text(text)
        if o['name'] in existing:results.append({'name':o['name'],'status':'existing'});continue
        reply=subprocess.run(['gz','service','-s','/world/'+data['world']+'/create','--reqtype','gz.msgs.EntityFactory','--reptype','gz.msgs.Boolean','--timeout','4000','--req','sdf: '+json.dumps(text)+' allow_renaming: false'],capture_output=True,text=True)
        if reply.returncode or 'data: true' not in reply.stdout:raise RuntimeError('Create failed: '+o['name']+' '+reply.stderr)
        results.append({'name':o['name'],'status':'created'})
    (root/'scenario.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');(root/'spawn.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results,indent=2))


if __name__=='__main__':main()
