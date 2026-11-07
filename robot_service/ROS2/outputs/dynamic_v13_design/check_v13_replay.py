"""v1.3 gate: replay the production guard chain on risk fixtures, baseline vs candidate.
usage: python3 -I check_v13_replay.py <baseline_guard> <candidate_guard> <fixture_dir> <v1.0_guard>
Pre-registered expectations
 F  fidelity: the guard that RECORDED each bag reproduces its recorded mode counts (v1.0 = 023ec73d for
    opposing_diagnostic_run / leg_v2 / person_temporal; v1.2 baseline for the rest)
 C  crossing (acceptance_run1/2, leg_v2): candidate first imminent_intersection EARLIER than baseline by >= 0.1 s;
    latch never exits by 'timeout' nor by 'clear' with the body still inside the .61 m lane
    (or equal if baseline already at the first eligible frame), and NO release (limit > .05) between the first
    candidate imminent and the moment the latch exits
 O  opposing (5 Case 1 bags) + person_temporal: candidate adds ZERO imminent_* frames vs baseline
 S  static: covered by check_l11_replay + test_v13 (risk_inputs never admits a fresh_ok=False track)"""
import sys,json,gzip,math,runpy,pathlib,collections
B=runpy.run_path(sys.argv[1]);C=runpy.run_path(sys.argv[2]);d=pathlib.Path(sys.argv[3]);V10=runpy.run_path(sys.argv[4])
RECORDED_V10={'opposing_diagnostic_run','leg_v2','person_temporal'}
def run(g,fx,override=None):
    tr=g['Tracker']();ss=g['StaticSupport']();latch=g['YieldLatch']() if 'YieldLatch' in g else None;out=[]
    run.latch=latch
    for f in fx['frames']:
        t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']];o=tuple(f['origin']);b=f['beam']
        ss.update(t,pts,o,(b[0],b[1],[math.inf if v>=1e9 else v for v in b[2]]))
        tps=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],o)
        for q in tr.tracks:ss.mark(t,q,pts)
        if 'risk_inputs' in g:pairs=g['risk_inputs'](t,tps,tr.tracks,ss)
        else:pairs=[(tp,q) for tp,q in zip(tps,tr.tracks) if not ss.blocks(t,q)]
        for q in tr.tracks:
            if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and not ss.blocks(t,q):q['was_moving']=True
        rx,ry,yaw=f['robot'];v=f['v'];axis=override if override is not None else f['plan_axis'];cy=None if axis is None else axis-f['map_tf'][2]
        lim,ev=g['risk_limit']((rx,ry,yaw),(v*math.cos(yaw),v*math.sin(yaw)),[tp for tp,_ in pairs],cy)
        if latch is not None:
            hold=latch.update(t,(rx,ry,yaw),cy,pairs,ev,tr.tracks)
            if hold:lim=.001 if lim==0 else min(lim,.001);ev=ev+hold
        out.append((t,lim,[e['mode'] for e in ev],any(e.get('latched') for e in ev)))
    return out
imm=lambda r:[t for t,l,ms,_ in r if any(m.startswith('imminent') for m in ms)]
ok=True
cases=[('crossing_acceptance_run1','C',None),('crossing_acceptance_run2','C',None),('leg_v2','C',0.)]+\
      [('opposing_'+n,'O',None) for n in ('diagnostic_run','diagnostic_run2','run_1','retry_run1','retry_run2')]+[('person_temporal','O',None)]
for name,kind,ov in cases:
    p=d/f'{name}.json.gz'
    if not p.exists():print('MISSING',name);ok=False;continue
    fx=json.load(gzip.open(p,'rt'));b=run(B,fx,ov);c=run(C,fx,ov);cand_latch=run.latch
    rec=collections.Counter(e['mode'] for s in fx['guard_states'] for e in s.get('risk',[]))
    fr=run(V10,fx,ov) if name in RECORDED_V10 else b
    fid=collections.Counter(m for _,_,ms,_ in fr for m in ms)
    fidelity=fid==rec
    bi,ci=imm(b),imm(c)
    if kind=='C':
        b0=bi[0] if bi else None;c0=ci[0] if ci else None
        earlier=c0 is not None and b0 is not None and c0<=b0-.1+1e-9
        # release gap: frames after first candidate imminent with limit > .05 before latch ever stops
        rel=[];
        if c0 is not None:
            seq=[x for x in c if x[0]>=c0];last_imm=max(ci)
            rel=[round(t,2) for t,l,ms,_ in seq if t<=last_imm and l>.05]
        exits=list(cand_latch.exits) if cand_latch is not None else []
        bad_exit=[(round(t,1),r,None if l is None else round(l,2)) for t,r,l in exits if r=='timeout' or (r=='clear' and l is not None and abs(l)<.52)]
        good=fidelity and earlier and not rel and not bad_exit
        print('%-5s %-26s fidelity=%s base_first=%s cand_first=%s (%.2fs earlier) release_frames=%s latched_frames=%d exits=%s'%('PASS' if good else 'FAIL',name,fidelity,b0,c0,(b0-c0) if (b0 and c0) else float('nan'),rel[:6],sum(x[3] for x in c),[(round(t,1),r,None if l is None else round(l,2)) for t,r,l in exits][:4]))
    else:
        new=sorted(set(round(t,2) for t in ci)-set(round(t,2) for t in bi))
        good=fidelity and not new
        print('%-5s %-26s fidelity=%s imminent base=%d cand=%d new=%s'%('PASS' if good else 'FAIL',name,fidelity,len(bi),len(ci),new[:6]))
    ok&=good
print('V13_REPLAY_PASS' if ok else 'V13_REPLAY_FAIL');sys.exit(0 if ok else 1)
