"""Audit Case 1 runs: global-plan detour side flips vs robot side vs actual dodge side."""
import csv, json, sys, glob, os
def side_of(path, px, py):
    ys=[p[1] for p in path if abs(p[0]-px)<0.3]
    if not ys: return 0
    dev=max(ys,key=lambda y:abs(y-py))-py
    return 0 if abs(dev)<0.10 else (1 if dev>0 else -1)   # +1 = north (map +y)
for d in sys.argv[1:]:
    tr=[r for r in csv.DictReader(open(os.path.join(d,'trajectory.csv'))) if r['phase']=='outbound']
    pp=[e for e in json.load(open(os.path.join(d,'planned_paths.json'))) if e['phase']=='outbound']
    sides=[];
    for e in pp:
        row=min(tr,key=lambda r:abs(float(r['sim_s'])-e['sim_s']))
        gap=float(row['proxy_x'])-float(row['x'])
        if not(-4.0<gap<-0.5) and not(0.5<abs(gap)<4.0): continue
        if abs(gap)>4.0 or abs(gap)<0.5: continue
        s=side_of(e['points'],float(row['proxy_x']),float(row['proxy_y']))
        if s: sides.append((round(e['sim_s'],1),s,round(float(row['y'])-float(row['proxy_y']),2)))
    flips=sum(1 for a,b in zip(sides,sides[1:]) if a[1]!=b[1])
    cl=[(float(r['clearance_m']),r) for r in tr if r['clearance_m']]
    m,r=min(cl,key=lambda c:c[0])
    dodge=1 if float(r['y'])>float(r['proxy_y']) else -1
    print(f"{d.split('outputs/')[1][:60]:60s} plan_flips={flips:2d} first_plan_side={sides[0][1] if sides else None} robot_rel_y_at_first={sides[0][2] if sides else None} dodge={'N' if dodge>0 else 'S'} min_clr={m:.3f}")
