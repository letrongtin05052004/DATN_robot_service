"""Case 2: robot yield pose, person final pose, latch release, max |yaw change| after release, resume time."""
import csv, json, sys, os
for d in sys.argv[1:]:
    tr=[r for r in csv.DictReader(open(os.path.join(d,'trajectory.csv'))) if r['phase']=='outbound']
    res=json.load(open(os.path.join(d,'result.json'))) if os.path.exists(os.path.join(d,'result.json')) else {}
    still=[r for r in tr if r['speed_mps'] and float(r['speed_mps'])<0.02 and float(r['sim_s'])>tr[0] and True] if False else None
    # yield pose: first time speed < 0.02 after start + 1s
    t0=float(tr[0]['sim_s']); y=None
    for r in tr:
        if float(r['sim_s'])>t0+1.5 and r['nav_v'] and abs(float(r['nav_v']))<0.01: y=r;break
    if not y: print(d,'no yield');continue
    ty=float(y['sim_s'])
    moved=[r for r in tr if float(r['sim_s'])>ty and r['nav_v'] and (abs(float(r['nav_v']))>0.02 or abs(float(r['nav_w']))>0.05)]
    rel=moved[0] if moved else None; trel=float(rel['sim_s']) if rel else None
    yaw0=float(y['yaw']); import math
    win=[r for r in tr if trel and trel<=float(r['sim_s'])<=trel+5]
    dy=max((abs(math.atan2(math.sin(float(r['yaw'])-yaw0),math.cos(float(r['yaw'])-yaw0))) for r in win),default=0)
    fast=[r for r in tr if trel and float(r['sim_s'])>trel and float(r['speed_mps'] or 0)>=0.3]
    tf=float(fast[0]['sim_s']) if fast else None
    print(f"{d.split('outputs/')[-1][:58]:58s} yield t{ty:.1f} rob=({float(y['x']):.2f},{float(y['y']):.2f}) per_end=({float(tr[-1]['proxy_x']):.2f},{float(tr[-1]['proxy_y']):.2f}) "
          f"release t{trel:.1f} (+{trel-ty:.1f}) max_dyaw5s={dy:.2f} v>=0.3 at +{(tf-trel) if tf else -1:.1f}s")
