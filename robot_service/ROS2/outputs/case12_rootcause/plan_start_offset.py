"""Per replan in first 3 s of crossing outbound: plan[0] - robot pose (map), and lateral of plan point 0.3 m ahead."""
import csv, json, sys, math
for d in sys.argv[1:]:
    tr = [x for x in csv.DictReader(open(f'{d}/trajectory.csv')) if x['phase'] == 'outbound']
    pp = [e for e in json.load(open(f'{d}/planned_paths.json')) if e['phase'] == 'outbound']
    t0 = float(tr[0]['sim_s']); out = []
    for e in pp:
        if e['sim_s'] - t0 > 3.0: break
        r = min(tr, key=lambda x: abs(float(x['sim_s']) - e['sim_s']))
        rx, ry = float(r['x']), float(r['y']); p0 = e['points'][0]
        out.append(f"{e['sim_s']-t0:.1f}:dy{p0[1]-ry:+.3f}/dx{p0[0]-rx:+.3f}")
    print(d.split('outputs/')[-1][:48], ' '.join(out[:9]))
