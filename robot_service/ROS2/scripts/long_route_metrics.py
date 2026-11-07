"""Post-process independent Gazebo pose samples for the long-route experiment."""
import math
import statistics
from obstacle_audit import footprint,polygon_distance
from long_route_scenario import obstacle_polygon


def percentile(values,p):
    if not values:return None
    a=sorted(values);i=(len(a)-1)*p/100;lo=int(i);hi=min(lo+1,len(a)-1)
    return a[lo]*(hi-i)+a[hi]*(i-lo) if hi!=lo else a[lo]


def summarize(report,trace,scenario):
    successful=[x for x in report['checkpoints'] if x.get('success') and 'error_world' in x]
    d=[x['error_world']['distance_xy_cm'] for x in successful]
    yaw=[abs(x['error_world']['delta_angle_deg']['yaw']) for x in successful]
    summary={'completed_checkpoints':len(successful),'planned_checkpoints':len(scenario['checkpoints']),'measured_checkpoints':len(successful),
        'position_xy_cm':{'mean':statistics.mean(d) if d else None,'rmse':math.sqrt(statistics.mean(x*x for x in d)) if d else None,
            'median':statistics.median(d) if d else None,'p95':percentile(d,95),'max':max(d) if d else None},
        'absolute_yaw_deg':{'mean':statistics.mean(yaw) if yaw else None,'p95':percentile(yaw,95),'max':max(yaw) if yaw else None},
        'obstacles':{},'travel_distance_m':0.,'motion_time_sim_s':0.,'stopped_time_sim_s':0.,'rotate_in_place_sim_s':0.}
    active=[p for p in trace if p['phase'].startswith('P') or p['phase']=='fallback_home']
    for u,v in zip(active,active[1:]):
        dt=v['sim_seconds']-u['sim_seconds']
        if not 0<dt<.3:continue
        distance=math.hypot(v['x']-u['x'],v['y']-u['y']);rate=abs(math.remainder(v['yaw']-u['yaw'],2*math.pi))/dt
        summary['travel_distance_m']+=distance
        if distance/dt>=.03:summary['motion_time_sim_s']+=dt
        else:
            summary['stopped_time_sim_s']+=dt
            if rate>.04:summary['rotate_in_place_sim_s']+=dt
    if active:summary['mission_duration_sim_s']=active[-1]['sim_seconds']-active[0]['sim_seconds']
    for o in scenario['obstacles']:
        poly=obstacle_polygon(o)
        near=[p for p in active if math.hypot(p['x']-o['x'],p['y']-o['y'])<2.5]
        if not near:
            summary['obstacles'][o['name']]={'encountered':False};continue
        q=min(near,key=lambda p:polygon_distance(footprint(p),poly))
        axis='x' if o['corridor'] in ['north','south'] else 'y'
        passing=[p for p in near if abs(p[axis]-o[axis])<.3]
        stopped=rotating=duration=0.
        for u,v in zip(near,near[1:]):
            dt=v['sim_seconds']-u['sim_seconds']
            if not 0<dt<.3:continue
            duration+=dt;speed=math.hypot(v['x']-u['x'],v['y']-u['y'])/dt
            rate=abs(math.remainder(v['yaw']-u['yaw'],2*math.pi))/dt
            if speed<.03:
                stopped+=dt
                if rate>.04:rotating+=dt
        summary['obstacles'][o['name']]={'near_duration_sim_s':duration,'near_stopped_sim_s':stopped,'near_rotate_in_place_sim_s':rotating,'encountered':bool(passing),'samples_near':len(near),'samples_passing':len(passing),
            'min_padded_footprint_clearance_cm':100*polygon_distance(footprint(q),poly),'pose_at_minimum':q}
    return summary
