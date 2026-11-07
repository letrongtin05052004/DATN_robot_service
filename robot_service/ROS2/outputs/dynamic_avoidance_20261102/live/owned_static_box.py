import sys,subprocess,json
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'scripts'))
from long_route_scenario import scenario,sdf
from gz.msgs10.entity_factory_pb2 import EntityFactory
from gz.msgs10.entity_pb2 import Entity
from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.scene_pb2 import Scene
from google.protobuf.text_format import MessageToString,Parse
name='adam_small_static_test_20261030'
def rpc(service,reqtype,reptype,req):
 p=subprocess.run(['gz','service','-s',service,'--reqtype',reqtype,'--reptype',reptype.DESCRIPTOR.full_name,'--timeout','8000','--req',req],text=True,capture_output=True,timeout=12)
 if p.returncode or not p.stdout.strip():raise RuntimeError('RPC unavailable: '+service)
 r=reptype();Parse(p.stdout,r);return r
scene=rpc('/world/iuh_x03_world/scene/info','gz.msgs.Empty',Scene,'')
exists=any(m.name==name for m in scene.model)
if sys.argv[1]=='spawn':
 if exists:raise RuntimeError('Owned test name already exists; refusing overwrite')
 msg=EntityFactory(sdf=sdf(scenario()['obstacles'][0]),allow_renaming=False)
 reply=rpc('/world/iuh_x03_world/create',msg.DESCRIPTOR.full_name,Boolean,MessageToString(msg))
elif sys.argv[1]=='remove':
 if not exists:raise RuntimeError('Owned model missing')
 msg=Entity(name=name,type=Entity.MODEL)
 reply=rpc('/world/iuh_x03_world/remove',msg.DESCRIPTOR.full_name,Boolean,MessageToString(msg))
else:raise ValueError('spawn/remove required')
if not reply.data:raise RuntimeError('Mutation refused')
print(json.dumps({'op':sys.argv[1],'name':name,'ack':True}))
