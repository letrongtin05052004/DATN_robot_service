"""L1.1 gate. usage: python3 -I check_l11_replay.py <baseline_guard> <candidate_guard> <static_dir> <person_dir> <rehearsal_fixture>
static (incl. rehearsal): candidate body/forecast/risk == 0. person: candidate == baseline on every metric."""
import sys,json,gzip,math,runpy,pathlib,inspect
B=runpy.run_path(sys.argv[1]);C=runpy.run_path(sys.argv[2]);sd,pd=pathlib.Path(sys.argv[3]),pathlib.Path(sys.argv[4]);reh=pathlib.Path(sys.argv[5])
STATIC=[reh]+[sd/n for n in ['static_cruise_run1_fixture.json.gz','static_fix_A_fixture.json.gz','static_fix_B_fixture.json.gz','static_native_v2_fixture.json.gz','static_noise_fixture.json.gz']]
PERSON=[pd/n for n in ['stopped_scan_fixture.json.gz','motion_opposing_fixture.json.gz','motion_crossing_fixture.json.gz']]
def run(frames,g,use):
    tr=g['Tracker']();ss=g['StaticSupport']() if use else None
    takes_origin=use and 'origin' in inspect.signature(ss.update).parameters
    m=dict(body=0,forecast=0,risk=0,hit=0,risk_hit=0,first=None,risk_first=None,demoted=0)
    for f in frames:
        t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']]
        if use:ss.update(t,pts,tuple(f['origin'])) if takes_origin else ss.update(t,pts)
        tracks=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],tuple(f['origin']))
        if use:
            for q in tr.tracks:
                d0=q.get('demoted',0);ss.mark(t,q,pts);m['demoted']+=q.get('demoted',0)-d0
            tracks=[tp for tp,q in zip(tracks,tr.tracks) if not ss.blocks(t,q)]
        fc=[(x,y) for x,y,vx,vy,age in tracks if age>=.45 and .15<math.hypot(vx,vy)<1.2]
        rk=[(x,y) for x,y,vx,vy,age in tracks if age>=.35 and .12<math.hypot(vx,vy)<1.5]
        for q in tr.tracks:
            if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and not (use and ss.blocks(t,q)):q['was_moving']=True
        body=[(q['x'],q['y']) for q in tr.tracks if q.get('was_moving')]
        m['body']+=len(body);m['forecast']+=len(fc);m['risk']+=len(rk)
        tru=f.get('truth')
        if tru and tru.get('present') and tru['speed']>.15:
            if any(math.dist(p,tru['center'])<.5 for p in body):m['hit']+=1;m['first']=m['first'] or t
            if any(math.dist(p,tru['center'])<.5 for p in rk):m['risk_hit']+=1;m['risk_first']=m['risk_first'] or t
    return m
ok=True
for path,kind in [(p,'static') for p in STATIC]+[(p,'person') for p in PERSON]:
    fr=json.load(gzip.open(path,'rt'))['frames'];b=run(fr,B,False);c=run(fr,C,True)
    keys=['body','forecast','risk','hit','risk_hit','first','risk_first']
    good=(c['body']==0 and c['forecast']==0 and c['risk']==0) if kind=='static' else all(b[k]==c[k] for k in keys)
    ok&=good;print('%-5s %-36s %-6s\n      baseline  %s\n      candidate %s'%('PASS' if good else 'FAIL',path.name,kind,{k:b[k] for k in keys},c))
print('L11_REPLAY_PASS' if ok else 'L11_REPLAY_FAIL');sys.exit(0 if ok else 1)
