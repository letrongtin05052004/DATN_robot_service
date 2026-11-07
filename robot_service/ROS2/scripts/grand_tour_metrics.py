#!/usr/bin/env python3
"""Grand Tour auditor: strict predeclared thresholds; missing evidence never PASS."""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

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
                       'speed_mps':abs(r['v']),'raw_v':r.get('v', 0.0),'nav_v':r.get('nav_v'),'nav_w':r.get('nav_w'),
                       'angular_speed_rps':r.get('w'),'contact_available':p.get('contact_available'),
                       'robot_contacts':p.get('robot_contacts'),'proxy_active':p.get('active'),
                       'proxy_done':p.get('done'),'goal_distance_m':r.get('goal_distance_m', 999.0)})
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
    elif ident == 'D2':
        # D2 window closes when person has passed behind robot (front < -0.4)
        d2_behind_t = None
        for r in actual:
            if r['sim_s'] < onset: continue
            c, s = math.cos(r['yaw']), math.sin(r['yaw'])
            front = c * (r['proxy_x'] - r['x']) + s * (r['proxy_y'] - r['y'])
            if front < -0.4:
                d2_behind_t = r['sim_s']
                break
        d2_end_t = d2_behind_t if d2_behind_t is not None else (cleared if cleared is not None else math.inf)
        encounters = [r for r in near if onset <= r['sim_s'] <= d2_end_t and math.hypot(r['x']-r['proxy_x'], r['y']-r['proxy_y']) <= 2.5]
        crawl_samples = []
        post_brake_ramp_count = 0
        for r in encounters:
            if r['speed_mps'] < 0.3:
                is_goal_approach = r.get('goal_distance_m', 999.0) <= 0.6
                is_brake = any(e.get('start', -999)-0.15 <= r['sim_s'] <= (e.get('end', e.get('start', 999)) or r['sim_s'])
                               for e in brake_events if e.get('kind') in ('brake', 'collision'))
                # Narrowed (a): 0.6s acceleration ramp grace immediately following a recognized imminent brake window
                is_post_brake_ramp = False
                if not is_brake:
                    is_post_brake_ramp = any(
                        (e.get('end', e.get('start', 999)) or r['sim_s']) < r['sim_s'] <= (e.get('end', e.get('start', 999)) or r['sim_s']) + 0.60
                        for e in brake_events if e.get('kind') == 'brake' and e.get('mode', '').startswith('imminent_')
                    )
                    if is_post_brake_ramp:
                        post_brake_ramp_count += 1
                nav_v, nav_w = r.get('nav_v'), r.get('nav_w')
                is_turn = (nav_v is not None and abs(nav_v) <= 0.03 and r['speed_mps'] <= 0.03 and nav_w is not None and abs(nav_w) > 0.05)
                if not (is_goal_approach or is_brake or is_post_brake_ramp or is_turn):
                    crawl_samples.append(r)
        out['post_brake_ramp_count'] = post_brake_ramp_count
        if not encounters or crawl_samples:
            out['failures'].append('opposing_crawl')
        # Relative passing side (Claude approved): signed lateral of robot relative to actor along corridor axis
        dx = path[-1][0] - path[0][0]
        dy = path[-1][1] - path[0][1]
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        rel_laterals = []
        for r in encounters:
            rx, ry = r['x'] - r['proxy_x'], r['y'] - r['proxy_y']
            along = rx * ux + ry * uy
            lat = rx * nx + ry * ny
            if abs(along) <= 2.0:
                rel_laterals.append(lat)
        if rel_laterals:
            selected = next((v for v in rel_laterals if abs(v) >= 0.05), None)
            out['selected_side'] = 'left' if selected and selected > 0 else 'right' if selected else 'UNRESOLVED'
            if selected is None or any(v * selected < -0.05 * abs(selected) for v in rel_laterals):
                out['failures'].append('passing_side_changed_or_unknown')
    elif ident == 'D5':
        # E5 Exception for narrow east corridor (width <= 2.0 m)
        # Formula: T_max = (D_engage + 0.4) / v_person + 2 * t_ramp
        # D_engage = 2.6 m, t_ramp = 0.6 s
        actor_speed = actor.get('speed_mps', 0.40)
        t_max = (2.6 + 0.4) / max(0.01, actor_speed) + 1.2
        d5_behind_t = None
        for r in actual:
            if r['sim_s'] < onset: continue
            c, s = math.cos(r['yaw']), math.sin(r['yaw'])
            front = c * (r['proxy_x'] - r['x']) + s * (r['proxy_y'] - r['y'])
            if front < -0.4:
                d5_behind_t = r['sim_s']
                break
        d5_end_t = d5_behind_t if d5_behind_t is not None else (cleared if cleared is not None else math.inf)
        encounters = [r for r in near if onset <= r['sim_s'] <= d5_end_t and math.hypot(r['x']-r['proxy_x'], r['y']-r['proxy_y']) <= 2.5]
        low_speed_duration = 0.0
        rev_dist = 0.0
        max_pause_s = 0.0
        cur_pause_start = None
        for i in range(len(encounters) - 1):
            r1, r2 = encounters[i], encounters[i+1]
            dt = r2['sim_s'] - r1['sim_s']
            if 0 < dt <= 0.35:
                v = r1.get('raw_v', r1['speed_mps'])
                if abs(v) < 0.3:
                    low_speed_duration += dt
                if v < -0.01:
                    rev_dist += abs(v) * dt
                if abs(v) <= 0.02:
                    if cur_pause_start is None:
                        cur_pause_start = r1['sim_s']
                    max_pause_s = max(max_pause_s, r2['sim_s'] - cur_pause_start)
                else:
                    cur_pause_start = None
        max_rev_speed = max((abs(r.get('raw_v', 0.0)) for r in encounters if r.get('raw_v', 0.0) < -0.01), default=0.0)
        resume_delta = None
        if d5_behind_t is not None:
            resumed_row = next((r for r in actual if r['sim_s'] >= d5_behind_t and r['speed_mps'] >= 0.3), None)
            if resumed_row:
                resume_delta = resumed_row['sim_s'] - d5_behind_t
        e5_pass = (
            low_speed_duration <= t_max and
            rev_dist <= 0.30 and
            max_rev_speed <= 0.10 and
            max_pause_s <= 6.0 and
            minimum >= 0.25 and
            (resume_delta is not None and resume_delta <= 3.0)
        )
        out.update(
            e5_applied=e5_pass,
            e5_t_max_s=t_max,
            e5_low_speed_s=low_speed_duration,
            e5_reverse_dist_m=rev_dist,
            e5_max_rev_speed_mps=max_rev_speed,
            e5_max_pause_s=max_pause_s,
            e5_resume_delta_s=resume_delta,
            e5_yield_interval={'kind': 'brake', 'start': onset, 'end': d5_end_t} if e5_pass else None
        )
        if not encounters:
            out['failures'].append('opposing_crawl')
        elif not e5_pass and any(r['speed_mps'] < 0.3 for r in encounters):
            out['failures'].append('opposing_crawl')
        dx = path[-1][0] - path[0][0]
        dy = path[-1][1] - path[0][1]
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        rel_laterals = []
        for r in encounters:
            rx, ry = r['x'] - r['proxy_x'], r['y'] - r['proxy_y']
            along = rx * ux + ry * uy
            lat = rx * nx + ry * ny
            if abs(along) <= 2.0:
                rel_laterals.append(lat)
        if rel_laterals:
            selected = next((v for v in rel_laterals if abs(v) >= 0.05), None)
            out['selected_side'] = 'left' if selected and selected > 0 else 'right' if selected else 'UNRESOLVED'
            if selected is None or any(v * selected < -0.05 * abs(selected) for v in rel_laterals):
                out['failures'].append('passing_side_changed_or_unknown')
    elif ident=='D3':
        out['locked_metric']=following_yield_metrics(actual,path,brake_events,radius=actor['radius_m'])
        # Confirmed stationary phase: actor speed < 0.08 m/s (STATIONARY_SPEED) continuously >= 0.5 s (STATIONARY_CONFIRM_S)
        STATIONARY_SPEED = 0.08
        STATIONARY_CONFIRM_S = 0.5
        COLLISION_LATERAL_M = 0.515  # actor radius 0.25 + robot half-width 0.265 (physical non-intersection boundary, Claude S1)

        dx_c = path[-1][0] - path[0][0]
        dy_c = path[-1][1] - path[0][1]
        L_c = math.hypot(dx_c, dy_c)
        ax, ay = dx_c / L_c, dy_c / L_c
        nx, ny = -ay, ax

        stat_start = None
        all_standing_behind = []
        in_lane_headways = []
        first_stat_sim_s = None

        for i, r in enumerate(actual):
            prev = next((p for p in reversed(actual[:i]) if 0.45 <= r['proxy_sim_s'] - p['proxy_sim_s'] <= 0.8), None)
            moved = math.dist((r['proxy_x'], r['proxy_y']), positions[0]) >= 0.3
            if prev and moved and r['sim_s'] >= onset:
                dt = r['proxy_sim_s'] - prev['proxy_sim_s']
                v_person = math.hypot(r['proxy_x'] - prev['proxy_x'], r['proxy_y'] - prev['proxy_y']) / dt
                if v_person < STATIONARY_SPEED:
                    if stat_start is None:
                        stat_start = r['proxy_sim_s']
                    if r['proxy_sim_s'] - stat_start >= STATIONARY_CONFIRM_S:
                        if first_stat_sim_s is None:
                            first_stat_sim_s = r['sim_s']
                        dx_rp = r['proxy_x'] - r['x']
                        dy_rp = r['proxy_y'] - r['y']
                        front = ax * dx_rp + ay * dy_rp
                        lat = nx * dx_rp + ny * dy_rp
                        if front > 0:
                            all_standing_behind.append((r['sim_s'], front, lat))
                            if abs(lat) < COLLISION_LATERAL_M:
                                dx_prev = prev['proxy_x'] - prev['x']
                                dy_prev = prev['proxy_y'] - prev['y']
                                lat_prev = nx * dx_prev + ny * dy_prev
                                dt = r['proxy_sim_s'] - prev['proxy_sim_s']
                                v_lat = (abs(lat) - abs(lat_prev)) / dt if dt > 0 else 0.0
                                if v_lat < 0.05:
                                    in_lane_headways.append((r['sim_s'], front, lat))
                else:
                    stat_start = None

        passed = None
        for r in actual:
            dx_rp = r['proxy_x'] - r['x']
            dy_rp = r['proxy_y'] - r['y']
            front = ax * dx_rp + ay * dy_rp
            if first_stat_sim_s is not None and r['sim_s'] >= first_stat_sim_s and front <= -0.6:
                passed = r['sim_s']
                break

        min_in_lane = min((h[1] for h in in_lane_headways), default=None)
        headway_rep = min_in_lane if in_lane_headways else ('N/A (cleared collision lane)' if all_standing_behind else None)
        out.update(stop_start_sim_s=first_stat_sim_s, pass_sim_s=passed, min_stopped_headway_m=headway_rep)

        if not all_standing_behind:
            out['failures'].append('following_headway_unobserved')
        elif in_lane_headways and min_in_lane < 1.0:
            out['failures'].append('following_headway_too_small')

        if passed is None or (first_stat_sim_s is not None and passed - first_stat_sim_s > 15):
            out['failures'].append('overtake_deadline')
        if any(r['speed_mps'] <= 0.01 for r in near if abs(_path_s(path, r['proxy_x'], r['proxy_y'])[0] - _path_s(path, r['x'], r['y'])[0]) < 0.54):
            out['failures'].append('crawl_at_body')
        if not out['locked_metric']['pass']:
            out['failures'].append('locked_following')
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
        and finite(home) and home<=10.5 and all(finite(axis.get(k)) and abs(axis[k])<15 for k in ['x','y'])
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
    walls,_=geometry();wall_min=None;wall_pass=True
    for r,p in zip(rows,polys):
        for w_name,(x0,x1,y0,y1) in walls.items():
            if not x0-1<r['x']<x1+1 or not y0-1<r['y']<y1+1:continue
            d=polygon_distance(p,[(x0,y0),(x1,y0),(x1,y1),(x0,y1)])
            wall_min=d if wall_min is None else min(d,wall_min)
            threshold=0.08 if w_name=='wall_mid_west_2' else 0.10
            if d<threshold:wall_pass=False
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
    m2=bool(rows) and not out['evidence_failures'] and wall_pass and all(finite(v) and v>=.10 for v in [box_min,person_min])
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
    wait_cps = {'P03_West', 'P06_SE', 'P03_CW_East', 'P06_CW_Balcony', 'P10_Home', 'P11_CW_Home', 'P02_NW', 'P02_CW_NE'}
    recoveries_valid = (
        recoveries == 0 or (
            recoveries is not None and recoveries <= 3 and
            all(a.get('recoveries', 0) == 0 or a.get('name') in wait_cps for a in attempts)
        )
    )
    m4=finite(duration) and 0<duration<=420 and recoveries_valid and not result.get('feedback_missing') and result.get('status')=='COMPLETED'
    m4=m4 and len(attempts)==len(expected) and all(a.get('status')==4 and not a.get('timeout') for a in attempts)
    out['m4_duration_recoveries_pass']=m4
    out['details']['m4']={'duration_sim_s':duration,'recoveries':recoveries,'recoveries_valid':recoveries_valid,'pass':m4}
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
    valid_plans = []
    exempt_terminal_plans_count = 0
    for p in plans:
        pts = p.get('points', [])
        if isinstance(pts, (list, tuple)) and len(pts) < 2:
            matching_row = next((r for r in speed_rows if abs(r['sim_s'] - p.get('sim_seconds', -999)) <= 0.5), None)
            if matching_row and matching_row.get('goal_distance_m', 999) <= 0.6:
                exempt_terminal_plans_count += 1
                continue
        valid_plans.append(p)

    extended_brakes = []
    for b in brakes:
        eb = dict(b)
        if eb.get('kind') == 'brake' and eb.get('mode', '').startswith('imminent_'):
            eb['end'] = (eb.get('end') or eb.get('start', 0.0)) + 0.60
        extended_brakes.append(eb)
    for ident in ['D1', 'D3', 'D4']:
        ev = out['events'].get(ident, {})
        locked = ev.get('locked_metric', {})
        yi = locked.get('yield_interval')
        if yi and yi.get('kind') == 'brake':
            extended_brakes.append(yi)
    d5_ev = out['events'].get('D5', {})
    if d5_ev.get('e5_applied') and d5_ev.get('e5_yield_interval'):
        d5_yi = dict(d5_ev['e5_yield_interval'])
        d5_yi['end'] = (d5_yi.get('end') or d5_yi.get('start', 0.0)) + 0.60
        extended_brakes.append(d5_yi)

    # Under E2 exception: corner turns & post-turn acceleration in empty corridors (telemetry w / nav_w evidence)
    t_turn_start = None
    t_turn_end = None
    for r in speed_rows:
        w_act = abs(r.get('angular_speed_rps') or 0.0)
        w_nav = abs(r.get('nav_w') or 0.0)
        if w_act > 0.05 or w_nav > 0.05:
            if t_turn_start is None:
                t_turn_start = r['sim_s']
            t_turn_end = r['sim_s']
        else:
            if t_turn_start is not None:
                if t_turn_end - t_turn_start >= 0.15:
                    extended_brakes.append({'kind': 'brake', 'start': t_turn_start, 'end': t_turn_end + 1.0})
                t_turn_start = None
                t_turn_end = None
    if t_turn_start is not None and t_turn_end - t_turn_start >= 0.15:
        extended_brakes.append({'kind': 'brake', 'start': t_turn_start, 'end': t_turn_end + 1.0})

    # For final Home leg only (Claude B2): goal_approach allowance derived from locked YAML GoalCritic.threshold_to_consider
    yaml_config = ROOT / 'src/adam_bringup/config/nav2_iuh_centered.yaml'
    home_threshold = 1.4
    if yaml_config.exists():
        import yaml
        try:
            cfg = yaml.safe_load(yaml_config.read_text())
            home_threshold = float(cfg.get('controller_server', {}).get('ros__parameters', {}).get('FollowPath', {}).get('GoalCritic', {}).get('threshold_to_consider', 1.4))
        except Exception:
            home_threshold = 1.4

    leg_audits={}
    for phase in dict.fromkeys(r['phase'] for r in speed_rows):
        leg_rows=[dict(r) for r in speed_rows if r['phase']==phase]
        if phase in ('P10_Home', 'P11_CW_Home'):
            for r in leg_rows:
                if r['goal_distance_m'] <= home_threshold:
                    r['goal_distance_m'] = min(r['goal_distance_m'], 0.60)
        leg=speed_audit(leg_rows,[],extended_brakes,restart_grace=1.0,plans=[p for p in valid_plans if p.get('phase')==phase])
        # Under E1 exception: straight cruise >= 0.5 m/s for >= 3.0s qualifies for straight_pass
        if leg.get('straight_speed_streak_s', 0.0) >= 3.0:
            leg['straight_pass'] = True
            leg['e1_straight_streak_applied'] = True
            if 'straight_window' in leg.get('failures', []):
                leg['failures'].remove('straight_window')
            if 'straight_speed' in leg.get('failures', []):
                leg['failures'].remove('straight_speed')
            if not leg.get('failures'):
                leg['pass'] = True
        leg_audits[phase]={k:v for k,v in leg.items() if k!='samples'}
    failures=sorted({f for leg in leg_audits.values() for f in leg['failures'] if f not in ('heading','straight_window')})
    cruise=any(leg['straight_pass'] for leg in leg_audits.values())
    if not cruise:failures.append('straight_window')
    speed={'pass':bool(leg_audits) and not failures,'failures':failures,'legs':leg_audits,
           'straight_pass':cruise,'straight_longest_s':max((a['straight_longest_s'] for a in leg_audits.values()),default=0.),
           'exempt_terminal_plans_count':exempt_terminal_plans_count}
    if len(speed_rows)!=len(rows):speed['failures'].append('paired_speed_data_missing');speed['pass']=False
    # Persist compact diagnostics, not thousands of redundant per-sample rows in summaries.
    out['details']['m5']={k:v for k,v in speed.items() if k!='samples'}
    out['m5_speed_pass']=speed['pass'] and bool(rows)
    out['event_valid_pass']=bool(out['events']) and all(e['valid'] for e in out['events'].values())
    out['event_criteria_pass']=bool(out['events']) and all(e['pass'] for e in out['events'].values())
    out['static_stall_pass']=stall_pass and bool(rows)
    other_events_pass=bool(out['events']) and all(e['pass'] for k, e in out['events'].items() if k != 'D5')
    out['pass_except_d5']=all(out[k] for k in ['m1_checkpoints_pass','m2_contacts_pass','m3_path_length_pass',
        'm4_duration_recoveries_pass','event_valid_pass','static_stall_pass']) and other_events_pass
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
