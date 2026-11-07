"""L1 acceptance replay. Exercises StaticSupport/Tracker FROM THE GUARD FILE UNDER TEST,
emulating process_scan consumer order (update -> tracker -> mark -> filter -> promote).
usage: python3 -I check_l1_static_support_replay.py <baseline_guard.py> <candidate_guard.py> <fixture_dir_static> <fixture_dir_person>
Gates: static fixtures -> candidate body/forecast/risk == 0 and baseline > 0 where it was > 0;
person fixtures -> candidate == baseline on every metric (body, truth hits, first hit, forecast, risk)."""
import sys,json,gzip,math,runpy,pathlib
base_g=runpy.run_path(sys.argv[1]);cand_g=runpy.run_path(sys.argv[2])
sd,pd=pathlib.Path(sys.argv[3]),pathlib.Path(sys.argv[4])
STATIC=['static_cruise_run1_fixture.json.gz','static_fix_A_fixture.json.gz','static_fix_B_fixture.json.gz','static_native_v2_fixture.json.gz','static_noise_fixture.json.gz']
PERSON=['stopped_scan_fixture.json.gz','motion_opposing_fixture.json.gz','motion_crossing_fixture.json.gz']
def run(frames,g,use):
    tr=g['Tracker']();ss=g['StaticSupport']() if use else None;m=dict(body=0,forecast=0,risk=0,hit=0,risk_hit=0,first=None,risk_first=None)
    for f in frames:
        t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']]
        if use:ss.update(t,pts)
        tracks=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],tuple(f['origin']))
        if use:
            for q in tr.tracks:ss.mark(t,q,pts)
            tracks=[tp for tp,q in zip(tracks,tr.tracks) if not ss.blocks(t,q)]
        fc=[(x,y) for x,y,vx,vy,age in tracks if age>=.45 and .15<math.hypot(vx,vy)<1.2]
        rk=[(x,y) for x,y,vx,vy,age in tracks if age>=.35 and .12<math.hypot(vx,vy)<1.5]
        for q in tr.tracks:
            if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and not (use and ss.blocks(t,q)):q['was_moving']=True
        body=[(q['x'],q['y']) for q in tr.tracks if q.get('was_moving')]
        m['body']+=len(body);m['forecast']+=len(fc);m['risk']+=len(rk)
        tru=f.get('truth')
        if tru and tru.get('present') and tru['speed']>.15:
            if any(math.dist(p,tru['center'])<.5 for p in body):
                m['hit']+=1;m['first']=m['first'] or t
            if any(math.dist(p,tru['center'])<.5 for p in rk):
                m['risk_hit']+=1;m['risk_first']=m['risk_first'] or t
    return m
ok=True
for name,d,kind in [(n,sd,'static') for n in STATIC]+[(n,pd,'person') for n in PERSON]:
    fr=json.load(gzip.open(d/name,'rt'))['frames'];b=run(fr,base_g,False);c=run(fr,cand_g,True)
    if kind=='static':good=c['body']==0 and c['forecast']==0 and c['risk']==0
    else:good=b==c
    ok&=good;print('%-6s %-38s %s\n       baseline  %s\n       candidate %s'%('PASS' if good else 'FAIL',name,kind,b,c))
print('L1_REPLAY_PASS' if ok else 'L1_REPLAY_FAIL');sys.exit(0 if ok else 1)
