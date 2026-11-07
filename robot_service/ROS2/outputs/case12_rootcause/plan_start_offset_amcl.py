"""Plan start offset vs AMCL map_pose (the pose Nav2 actually used), plus start pose truth-vs-AMCL, first 2 s."""
import csv, json, sys
for d in sys.argv[1:]:
    tr = [x for x in csv.DictReader(open(f'{d}/trajectory.csv')) if x['phase'] == 'outbound' and x['map_pose']]
    pp = [e for e in json.load(open(f'{d}/planned_paths.json')) if e['phase'] == 'outbound']
    t0 = float(tr[0]['sim_s']); mp0 = json.loads(tr[0]['map_pose'])
    offs = []
    for e in pp:
        if e['sim_s'] - t0 > 2.0: break
        r = min(tr, key=lambda x: abs(float(x['sim_s']) - e['sim_s'])); m = json.loads(r['map_pose'])
        offs.append(e['points'][0][1] - m[1])
    w = [float(x['nav_w']) for x in tr if x['nav_w'] and float(x['sim_s']) - t0 < 1.0]
    print(f"{d.split('outputs/')[-1].split('/nav_output')[0][-30:]:30s} truth=({float(tr[0]['x']):.3f},{float(tr[0]['y']):.3f}) amcl=({mp0[0]:.3f},{mp0[1]:.3f}) "
          f"plan0_dy_vs_amcl mean={sum(offs)/len(offs):+.3f} [{min(offs):+.3f},{max(offs):+.3f}] mean_w_1s={sum(w)/len(w):+.3f}")
