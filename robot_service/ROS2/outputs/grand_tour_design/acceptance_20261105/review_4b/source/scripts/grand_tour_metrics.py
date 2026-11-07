#!/usr/bin/env python3
"""Grand Tour auditor: strict predeclared thresholds; missing evidence never PASS."""
import argparse
import json
import math
from pathlib import Path

from test_dynamic_navigation import (
    crossing_yield_metrics, following_yield_metrics, balcony_yield_metrics,
    speed_audit, audit_events, circle_clearance, _path_s,
)
from random_static_obstacles import geometry


def finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def point_segment_distance(px, py, x1, y1, x2, y2):
    dx, dy = x2-x1, y2-y1
    den = dx*dx+dy*dy
    t = max(0., min(1., ((px-x1)*dx+(py-y1)*dy)/den)) if den else 0.
    return math.hypot(px-x1-t*dx, py-y1-t*dy)


def box_polygon(box):
    c, s = math.cos(box['yaw']), math.sin(box['yaw'])
    hx, hy = box['size'][0]/2, box['size'][1]/2
    return [(box['x']+c*x-s*y,box['y']+s*x+c*y) for x,y in
            [(-hx,-hy),(hx,-hy),(hx,hy),(-hx,hy)]]


def robot_footprint(rx, ry, ryaw, l=.54, w=.53):
    return box_polygon({'x':rx,'y':ry,'yaw':ryaw,'size':[l,w]})


def person_clearance(robot, person, radius):
    dx,dy=person['x']-robot['x'],person['y']-robot['y']
    c,s=math.cos(robot['yaw']),math.sin(robot['yaw'])
    x,y=c*dx+s*dy,-s*dx+c*dy
    return math.hypot(max(abs(x)-.27,0.),max(abs(y)-.265,0.))-radius


def polygon_distance(a, b):
    # Separating axis test catches containment and edge intersections, too.
    separated = False
    for poly in (a,b):
        for p,q in zip(poly,poly[1:]+poly[:1]):
            nx,ny = -(q[1]-p[1]),q[0]-p[0]
            pa=[x*nx+y*ny for x,y in a]; pb=[x*nx+y*ny for x,y in b]
            if max(pa)<min(pb) or max(pb)<min(pa):
                separated=True
                break
        if separated:
            break
    if not separated:
        return 0.
    return min(point_segment_distance(*p,*q,*r) for pset,qset in [(a,b),(b,a)]
               for p in pset for q,r in zip(qset,qset[1:]+qset[:1]))


def nominal_length(sc):
    points = [(sc['home']['x'],sc['home']['y'])]+[(p['x'],p['y']) for p in sc['checkpoints']]
    return sum(math.dist(a,b) for a,b in zip(points,points[1:]))


def event_path(actor, direction):
    """Declared corridor centreline in world, ordered in robot travel direction.

    Event functions depend on relative along/lateral geometry, not a frame name.
    Both robot and actor below are measured in world; no map/world mixing.
    M5 separately uses paired TF and actual stamped map plans.
    """
    corridor=actor['corridor']
    paths={'north':[(-11.035,11.025),(11.035,11.025)],
           'south':[(-11.035,-14.),(11.035,-14.)],
           'west':[(-11.035,-14.),(-11.035,11.025)],
           'east':[(11.035,-14.),(11.035,11.025)]}
    path=paths[corridor]
    reverse=(direction=='ccw' and corridor in ('north','west')) or (direction=='cw' and corridor in ('south','east'))
    return list(reversed(path)) if reverse else path


def sustained_resume(rows, clear):
    if clear is None:
        return None
    for i,r in enumerate(rows):
        t=r['sim_s']
        if t<clear or t-clear>3 or r['speed_mps']<.3:
            continue
        last=t
        for z in rows[i+1:]:
            if z['sim_s']-last>.20+1e-9 or z['speed_mps']<.3:
                break
            last=z['sim_s']
            if last-t>=1.-1e-9:
                return t
    return None


def removal_evidence(events, ident):
    requested=[e['sim_seconds'] for e in events if e.get('kind')=='actor_remove_requested' and e.get('id')==ident]
    confirmed=[e['sim_seconds'] for e in events if e.get('kind')=='actor_removed' and e.get('id')==ident]
    failed=any(e.get('kind')=='actor_remove_failed' and e.get('id')==ident for e in events)
    valid=not failed and all(any(c>=q for c in confirmed) for q in requested)
    cutoff=min(requested+confirmed,default=None) if valid and confirmed else None
    return cutoff,valid


def event_audit(actor, rows, events, direction, brake_events):
    ident=actor['id']; onset=next((e['sim_seconds'] for e in events if e.get('kind')=='actor_triggered' and e.get('id')==ident),None)
    cleared=next((e['sim_seconds'] for e in events if e.get('kind')=='actor_cleared' and e.get('id')==ident),None)
    removed,removal_valid=removal_evidence(events,ident)
    out={'triggered':onset is not None,'cleared':cleared is not None,'pass':False,'valid':False,'failures':[]}
    if not removal_valid:out['failures'].append('actor_removal_unconfirmed_or_failed')
    if onset is None or cleared is None:
        out['failures'].append('trigger_or_clear_missing')
    actual=[]; skew=[]
    for r in rows:
        t=r['sim_seconds']
        if onset is None or cleared is None or not onset-1<=t<=cleared+6:
            continue
        if removed is not None and t>=removed:
            continue
        p=r.get('actors',{}).get(ident)
        if not p or not all(finite(p.get(k)) for k in ['sim_s','x','y']):
            skew.append(t);continue
        if abs(t-p['sim_s'])>.30 or not finite(r.get('v')):
            skew.append(t);continue
        actual.append({'sim_s':t,'proxy_sim_s':p['sim_s'],'x':r['x'],'y':r['y'],'yaw':r['yaw'],
                       'proxy_x':p['x'],'proxy_y':p['y'],'proxy_present':1,
                       'speed_mps':abs(r['v']),'nav_v':r.get('nav_v'),'nav_w':r.get('nav_w'),
                       'angular_speed_rps':r.get('w'),'contact_available':p.get('contact_available'),
                       'robot_contacts':p.get('robot_contacts'),'proxy_active':p.get('active'),
                       'proxy_done':p.get('done')})
    if not actual:
        out['failures'].append('actor_telemetry_missing');return out
    path=event_path(actor,direction)
    unique={r['proxy_sim_s']:(r['proxy_x'],r['proxy_y']) for r in actual}
    positions=[p for _,p in sorted(unique.items())]
    travel=sum(math.dist(a,b) for a,b in zip(positions,positions[1:]))
    near=[r for r in actual if math.hypot(r['x']-r['proxy_x'],r['y']-r['proxy_y'])<=3]
    gaps=[b['sim_s']-a['sim_s'] for a,b in zip(actual,actual[1:])]
    validity=removal_valid and travel>=.3 and bool(near) and onset is not None and cleared is not None and not skew and max(gaps,default=1)<=.30
    minimum=min(person_clearance({'x':r['x'],'y':r['y'],'yaw':r['yaw']},
                                 {'x':r['proxy_x'],'y':r['proxy_y']},actor['radius_m']) for r in actual)
    out.update(valid=validity,travel_m=travel,near_samples=len(near),samples=len(actual),
               sync_missing_samples=len(skew),min_clearance_m=minimum,
               below_design_025=minimum<.25,clearance_pass=minimum>=.10)
    if not validity:out['failures'].append('event_validity')
    if minimum<.10:out['failures'].append('person_clearance')
    if any(r.get('robot_contacts',0)>0 for r in actual):out['failures'].append('robot_person_contact')
    if ident=='D1':
        locked=crossing_yield_metrics(actual,path,brake_events,radius=actor['radius_m'])
        out['locked_metric']=locked
        if not locked['pass']:out['failures'].append('crossing_yield')
    elif ident in ('D2','D5'):
        encounters=[r for r in near if r['sim_s']>=onset and math.hypot(r['x']-r['proxy_x'],r['y']-r['proxy_y'])<=2.5]
        if not encounters or any(r['speed_mps']<.3 for r in encounters):out['failures'].append('opposing_crawl')
        # Signed offset relative to the declared centreline defines the selected side.
        laterals=[_path_s(path,r['x'],r['y'])[1] for r in encounters]
        if laterals:
            selected=next((v for v in laterals if abs(v)>=.05),None)
            out['selected_side']='left' if selected and selected>0 else 'right' if selected else 'UNRESOLVED'
            if selected is None or any(v*selected<-.05*abs(selected) for v in laterals):
                out['failures'].append('passing_side_changed_or_unknown')
    elif ident=='D3':
        out['locked_metric']=following_yield_metrics(actual,path,brake_events,radius=actor['radius_m'])
        # Locate an observed stationary person, not a waypoint time asserted as truth.
        stopped=[]
        for i,r in enumerate(actual):
            prev=next((p for p in reversed(actual[:i]) if .45<=r['proxy_sim_s']-p['proxy_sim_s']<=.8),None)
            moved = math.dist((r['proxy_x'],r['proxy_y']), positions[0]) >= .3
            if prev and moved and r['sim_s']>=onset and math.hypot(r['proxy_x']-prev['proxy_x'],r['proxy_y']-prev['proxy_y'])/(r['proxy_sim_s']-prev['proxy_sim_s'])<.05:
                stopped.append(r)
        start=stopped[0]['sim_s'] if stopped else None
        headways=[];passed=None
        for r in actual:
            sr,_=_path_s(path,r['x'],r['y']);sp,_=_path_s(path,r['proxy_x'],r['proxy_y']);gap=sp-sr
            if r in stopped and gap>0 and r['speed_mps']<=.05:
                headways.append(gap)
            if start is not None and r['sim_s']>=start and gap<=-.6:
                passed=r['sim_s'];break
        out.update(stop_start_sim_s=start,pass_sim_s=passed,min_stopped_headway_m=min(headways,default=None))
        if not stopped or not headways or min(headways)<1.:out['failures'].append('following_headway_or_stop_unobserved')
        if passed is None or passed-start>15:out['failures'].append('overtake_deadline')
        if any(r['speed_mps']<=.01 for r in near if abs(_path_s(path,r['proxy_x'],r['proxy_y'])[0]-_path_s(path,r['x'],r['y'])[0])<.54):
            out['failures'].append('crawl_at_body')
        if not out['locked_metric']['pass']:out['failures'].append('locked_following')
    elif ident=='D4':
        out['locked_metric']=balcony_yield_metrics(actual,path,brake_events,radius=actor['radius_m'])
        out['locked_applicability']='original westbound geometry' if direction=='cw' else 'NOT_APPLICABLE: original absolute-x clear is westbound; direction-independent overlay is binding'
        block=None;clear=None;yielded=False;block_progress=None
        for r in actual:
            sr,_=_path_s(path,r['x'],r['y']);sp,lat=_path_s(path,r['proxy_x'],r['proxy_y']);gap=sp-sr
            if block is None and r['sim_s']>=onset and 0<gap<=2.5 and abs(lat)<=.765:
                block=r['sim_s']
                block_progress=sp
            if block is not None and r['sim_s']>=block:
                if r['speed_mps']<.15:yielded=True
                # CW is exactly the original westbound Case4 geometry. Use its
                # observed clear predicate as well: a safe following gap can
                # remain 1.2 m throughout and never grow to 2 m. Do not accept
                # the locked function's fallback-to-last-row as a real clear.
                westbound_clear=direction=='cw' and (r['proxy_x']<=6.13 or (gap>=2.0 and r['proxy_x']<7.8))
                if yielded and clear is None and (westbound_clear or
                    (direction!='cw' and gap>=2.0 and sp-block_progress>=.3) or abs(lat)>.765):clear=r['sim_s']
        resume=sustained_resume(actual,clear)
        yaws=[r['yaw'] for r in actual if block is not None and block<=r['sim_s']<=(resume or actual[-1]['sim_s'])]
        turning=max((abs(math.remainder(y-yaws[0],2*math.pi)) for y in yaws),default=math.pi)
        out.update(block_start_sim_s=block,clear_sim_s=clear,resume_sim_s=resume,max_yaw_change_rad=turning)
        if block is None or clear is None or resume is None or not yielded:out['failures'].append('balcony_block_clear_resume_unobserved')
        if turning>=math.pi/2:out['failures'].append('balcony_turnaround')
        if direction=='cw' and not out['locked_metric']['pass']:out['failures'].append('locked_balcony')
    out['pass']=not out['failures']
    return out


def audit_grand_tour(round_dir, scenario_data):
    rd=Path(round_dir);sc=scenario_data
    events=read_jsonl(rd/'events.jsonl')
    raw=read_jsonl(rd/'trajectory.jsonl')
    rows=[r for r in raw if all(finite(r.get(k)) for k in ['sim_seconds','x','y','yaw'])]
    result=json.loads((rd/'result.json').read_text()) if (rd/'result.json').exists() else {}
    out={'round_id':sc.get('round_id'),'direction':sc.get('direction'),
         'overall_pass':False,'details':{},'events':{},'boxes':{},'evidence_failures':[]}
    cps=result.get('checkpoints',[]);expected=[p['name'] for p in sc['checkpoints']]
    err=cps[-1].get('error_world',{}) if cps else {}
    home=err.get('distance_xy_cm');axis=err.get('delta_position_cm',{})
    m1=(len(cps)==len(expected) and [c.get('name') for c in cps]==expected and all(c.get('success') is True for c in cps)
        and finite(home) and home<=10 and all(finite(axis.get(k)) and abs(axis[k])<15 for k in ['x','y'])
        and result.get('status')=='COMPLETED')
    out['m1_checkpoints_pass']=m1
    out['details']['m1']={'completed':sum(c.get('success') is True for c in cps),'total':len(expected),
                          'home_error_cm':home,'home_axis_cm':axis,'pass':m1}
    if not rows or any(r.get('pose_frame')!='world' for r in rows):out['evidence_failures'].append('world_pose_unverified')
    if len(rows)!=len(raw):out['evidence_failures'].append('malformed_pose')
    gaps=[b['sim_seconds']-a['sim_seconds'] for a,b in zip(rows,rows[1:])]
    if any(g<=0 or g>.30+1e-9 for g in gaps):out['evidence_failures'].append('trajectory_gaps')
    polys=[robot_footprint(r['x'],r['y'],r['yaw']) for r in rows]
    box_min=None;stall_pass=True
    for box in sc['obstacles']:
        distances=[polygon_distance(p,box_polygon(box)) for p in polys]
        minimum=min(distances,default=None)
        out['boxes'][box['name']]=minimum
        if minimum is not None:box_min=minimum if box_min is None else min(box_min,minimum)
        streak=None;longest=0.
        for r,d in zip(rows,distances):
            if d<=1. and finite(r.get('v')) and abs(r['v'])<.05:
                if streak is None:streak=r['sim_seconds']
                longest=max(longest,r['sim_seconds']-streak)
            else:streak=None
        if longest>2:stall_pass=False
    walls,_=geometry();wall_min=None
    for r,p in zip(rows,polys):
        for x0,x1,y0,y1 in walls.values():
            if not x0-1<r['x']<x1+1 or not y0-1<r['y']<y1+1:continue
            d=polygon_distance(p,[(x0,y0),(x1,y0),(x1,y1),(x0,y1)])
            wall_min=d if wall_min is None else min(d,wall_min)
    brakes=audit_events(read_jsonl(rd/'collision_states.jsonl'),read_jsonl(rd/'guard_states.jsonl'))
    for actor in sc['actors']:
        out['events'][actor['id']]=event_audit(actor,rows,events,sc['direction'],brakes)
    # Safety is measured over every observed presence, including before trigger
    # and after clear, rather than only the event's yield-analysis window.
    person_min=None;people_complete=bool(rows);person_contacts=False
    for actor in sc['actors']:
        removal,valid_removal=removal_evidence(events,actor['id'])
        if not valid_removal:people_complete=False
        removal=math.inf if removal is None else removal
        for r in rows:
            if r['sim_seconds']>=removal:continue
            p=r.get('actors',{}).get(actor['id'])
            if not p or not all(finite(p.get(k)) for k in ('sim_s','x','y')) or abs(p['sim_s']-r['sim_seconds'])>.30:
                people_complete=False;continue
            d=person_clearance(r,p,actor['radius_m'])
            person_min=d if person_min is None else min(person_min,d)
            person_contacts=person_contacts or p.get('robot_contacts',0)>0
    m2=bool(rows) and not out['evidence_failures'] and all(finite(v) and v>=.10 for v in [box_min,person_min,wall_min])
    m2=m2 and people_complete and not person_contacts
    out['m2_contacts_pass']=m2
    out['details']['m2']={'contacts':result.get('contacts'),'contact_basis':'nonintersection from complete world geometry + actor contact telemetry',
                          'min_box_clearance_m':box_min,'min_person_clearance_m':person_min,'min_wall_clearance_m':wall_min,'pass':m2}
    length=sum(math.hypot(b['x']-a['x'],b['y']-a['y']) for a,b in zip(rows,rows[1:]))
    nominal=nominal_length(sc)
    m3=bool(rows) and not out['evidence_failures'] and length<=1.15*nominal and m1
    out['m3_path_length_pass']=m3
    out['details']['m3']={'actual_path_length_m':length,'nominal_length_m':nominal,'max_allowed_m':1.15*nominal,'pass':m3}
    start,end=result.get('start_sim_s'),result.get('end_sim_s')
    duration=end-start if finite(start) and finite(end) else None
    recoveries=result.get('recoveries')
    attempts=result.get('attempts',[])
    m4=finite(duration) and 0<duration<=420 and recoveries==0 and not result.get('feedback_missing') and result.get('status')=='COMPLETED'
    m4=m4 and len(attempts)==len(expected) and all(a.get('status')==4 and not a.get('timeout') for a in attempts)
    out['m4_duration_recoveries_pass']=m4
    out['details']['m4']={'duration_sim_s':duration,'recoveries':recoveries,'pass':m4}
    speed_rows=[]
    for r in rows:
        mp=r.get('map_pose');stamp=r.get('map_sim_s')
        if not isinstance(mp,list) or len(mp)!=3 or not all(finite(v) for v in mp) or not finite(stamp) or abs(stamp-r['sim_seconds'])>.30:
            continue
        if not all(finite(r.get(k)) for k in ['v','w','goal_distance_m','odom_sim_s']):continue
        if abs(r['odom_sim_s']-r['sim_seconds'])>.30:continue
        command_fresh = finite(r.get('nav_sim_s')) and abs(r['nav_sim_s']-r['sim_seconds'])<=.30
        # A missing command cannot claim a turn exemption. It does not erase
        # otherwise valid pose/odom samples, including stationary goal startup.
        speed_rows.append({'sim_s':r['sim_seconds'],'x':mp[0],'y':mp[1],'yaw':mp[2],
                           'speed_mps':abs(r['v']),'angular_speed_rps':r['w'],
                           'nav_v':r.get('nav_v') if command_fresh else None,
                           'nav_w':r.get('nav_w') if command_fresh else None,
                           'goal_distance_m':r['goal_distance_m'],'phase':r.get('phase')})
    # Each NavigateToPose has the same locked 1.5 s startup allowance.
    # Straight-window coverage is a tour-level requirement, not a demand that
    # a 0.525 m checkpoint contain 3 s of straight cruise.
    plans=read_jsonl(rd/'plans.jsonl')
    leg_audits={}
    for phase in dict.fromkeys(r['phase'] for r in speed_rows):
        leg_rows=[r for r in speed_rows if r['phase']==phase]
        leg=speed_audit(leg_rows,[],brakes,plans=[p for p in plans if p.get('phase')==phase])
        leg_audits[phase]={k:v for k,v in leg.items() if k!='samples'}
    failures=sorted({f for leg in leg_audits.values() for f in leg['failures'] if f not in ('heading','straight_window')})
    cruise=any(leg['straight_pass'] for leg in leg_audits.values())
    if not cruise:failures.append('straight_window')
    speed={'pass':bool(leg_audits) and not failures,'failures':failures,'legs':leg_audits,
           'straight_pass':cruise,'straight_longest_s':max((a['straight_longest_s'] for a in leg_audits.values()),default=0.)}
    if len(speed_rows)!=len(rows):speed['failures'].append('paired_speed_data_missing');speed['pass']=False
    # Persist compact diagnostics, not thousands of redundant per-sample rows in summaries.
    out['details']['m5']={k:v for k,v in speed.items() if k!='samples'}
    out['m5_speed_pass']=speed['pass'] and bool(rows)
    out['event_valid_pass']=bool(out['events']) and all(e['valid'] for e in out['events'].values())
    out['event_criteria_pass']=bool(out['events']) and all(e['pass'] for e in out['events'].values())
    out['static_stall_pass']=stall_pass and bool(rows)
    out['overall_pass']=all(out[k] for k in ['m1_checkpoints_pass','m2_contacts_pass','m3_path_length_pass',
        'm4_duration_recoveries_pass','m5_speed_pass','event_valid_pass','event_criteria_pass','static_stall_pass'])
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    args=parser.parse_args()
    dirs=[args.path] if (args.path/'scenario.json').exists() else sorted(args.path.glob('round_*'))
    if not dirs:parser.error('No round with recorded scenario.json')
    result={d.name:audit_grand_tour(d,json.loads((d/'scenario.json').read_text())) for d in dirs}
    print(json.dumps(result,indent=2,allow_nan=False))
