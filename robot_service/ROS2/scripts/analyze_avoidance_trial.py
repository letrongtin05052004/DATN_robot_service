#!/usr/bin/env python3
"""Compare physical pose samples around the same obstacle; no ROS calls."""
import argparse
import json
import math
from pathlib import Path

LEGS=['outbound_point','return_home_online_replanning']


def analyze(result_path):
    result=json.loads(result_path.read_text())
    trace=json.loads(result_path.with_name(result_path.stem+'_trajectory.json').read_text())
    summary={'status':result['status'],'avoidance_verified':result.get('avoidance_verified',False),'legs':{}}
    for leg in LEGS:
        samples=[p for p in trace if p['phase']==leg]
        total=stopped=rotation=0.;distance=0.;stop_episodes=0;was_stopped=False
        for u,v in zip(samples,samples[1:]):
            dt=v['sim_seconds']-u['sim_seconds']
            if not (0<dt<.3 and -.5<u['x']<4.5 and 9.8<u['y']<12.3):
                was_stopped=False;continue
            ds=math.hypot(v['x']-u['x'],v['y']-u['y'])
            angular=abs(math.remainder(v['yaw']-u['yaw'],2*math.pi))/dt
            total+=dt;distance+=ds
            slow=ds/dt<.03
            if slow:
                stopped+=dt
                if not was_stopped:stop_episodes+=1
                if angular>.04:rotation+=dt
            was_stopped=slow
        approaches=[p for p in samples if (2.25<p['x']<5.5 if leg=='outbound_point' else -1.5<p['x']<1.75)
                    and abs(p['y']-11.025)>.1]
        first=approaches[0] if approaches else None
        clearance=result.get('clearance_audit',{}).get(leg,{})
        summary['legs'][leg]={'region':'world x in (-0.5,4.5), y in (9.8,12.3)',
            'roi_duration_sim_s':total,'stopped_sim_s':stopped,'rotation_while_stopped_sim_s':rotation,
            'stop_episodes':stop_episodes,'mean_speed_mps':distance/total if total else None,
            'first_10cm_departure_in_approach':first,
            'forward_distance_to_box_center_at_departure_m':abs(first['x']-2.) if first else None,
            'min_padded_footprint_clearance_cm':clearance.get('min_padded_footprint_clearance_cm')}
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--trial',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    a,b=analyze(args.baseline),analyze(args.trial);out={'baseline':a,'trial':b}
    out['criteria']={'minimum_sampled_clearance_cm':17.,'minimum_rotation_stop_reduction_fraction':.5,'minimum_total_stop_reduction_fraction':.5}
    out['accepted']=b['status']=='COMPLETED' and b['avoidance_verified'] and all(
        b['legs'][leg]['min_padded_footprint_clearance_cm'] is not None and
        b['legs'][leg]['min_padded_footprint_clearance_cm']>=17. and
        b['legs'][leg]['rotation_while_stopped_sim_s']<=.5*a['legs'][leg]['rotation_while_stopped_sim_s'] and
        b['legs'][leg]['stopped_sim_s']<=.5*a['legs'][leg]['stopped_sim_s'] for leg in LEGS)
    args.output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(out,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
