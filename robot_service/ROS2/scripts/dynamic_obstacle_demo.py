#!/usr/bin/env python3
"""Spawn/enable/pause/remove only ADAM scripted obstacle models in the current world."""
import argparse,json,time
from pathlib import Path
from dynamic_scenarios import TransportClient,scenario,model_sdf,check_spawn_clear

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['spawn','pause','resume','remove']);p.add_argument('--case',choices=['crossing','opposing','balcony'],default='crossing');p.add_argument('--shape',choices=['person','proxy'],default='person');p.add_argument('--loop',action='store_true');p.add_argument('--paused',action='store_true');p.add_argument('--run',action='store_true');p.add_argument('--output-dir',type=Path,default=Path('outputs/dynamic_demo'));a=p.parse_args()
 if not a.run:p.error('--run required for scene changes')
 rpc=TransportClient();name='adam_dynamic_'+a.case
 try:
  if a.action=='spawn':
   data=scenario(a.case,a.loop,person=a.shape=='person');sdf=model_sdf(data);a.output_dir.mkdir(parents=True,exist_ok=True)
   (a.output_dir/'scenario.json').write_text(json.dumps(data,indent=2)+'\n');(a.output_dir/'proxy.sdf').write_text(sdf)
   check_spawn_clear(data)
   rpc.call('spawn',name=name,sdf=sdf)
   if not a.paused:time.sleep(.5);rpc.call('enable',name=name,enabled=True)
   print('Paused obstacle:' if a.paused else 'Moving obstacle:',name,'closed loop' if a.loop else 'single pass')
  elif a.action=='remove':rpc.call('remove',name=name);print('Removed',name)
  else:rpc.call('enable',name=name,enabled=a.action=='resume');print(a.action,name)
 finally:rpc.close()

if __name__=='__main__':main()
