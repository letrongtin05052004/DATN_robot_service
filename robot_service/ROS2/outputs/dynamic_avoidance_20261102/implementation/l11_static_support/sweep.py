import sys,json,gzip,math,runpy
g=runpy.run_path('/tmp/l11/guard_l1.py');S=g['StaticSupport']
D='outputs/dynamic_avoidance_20261102/implementation/';F=D+'l1l2_static_support/fixtures/'
fx={n:json.load(gzip.open(p,'rt'))['frames'] for n,p in [('reh','/tmp/l1r/rehearsal_leg2.json.gz'),('run1',F+'static_cruise_run1_fixture.json.gz'),('A',F+'static_fix_A_fixture.json.gz'),('B',F+'static_fix_B_fixture.json.gz'),('noise',F+'static_noise_fixture.json.gz'),('stop',D+'stopped_scan_fixture.json.gz'),('opp',D+'motion_opposing_fixture.json.gz'),('cross',D+'motion_crossing_fixture.json.gz')]}
def run(fr):
    tr=g['Tracker']();ss=S();body=risk=0;first=None
    for f in fr:
        t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']];ss.update(t,pts,tuple(f['origin']))
        tp=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],tuple(f['origin']))
        for q in tr.tracks:ss.mark(t,q,pts)
        risk+=sum(1 for (x,y,vx,vy,age),q in zip(tp,tr.tracks) if age>=.35 and .12<math.hypot(vx,vy)<1.5 and not ss.blocks(t,q))
        for q in tr.tracks:
            if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and not ss.blocks(t,q):q['was_moving']=True
        b=sum(1 for q in tr.tracks if q.get('was_moving'));body+=b
        if b and first is None:first=t
    return body,risk,first
base=None
for k,v in [('default',None),('FRESH_MIN',.3),('FRESH_MIN',.7),('FRESH_MARGIN',.05),('FRESH_MARGIN',.20),('FRESH_WINDOW',.6),('FRESH_WINDOW',1.5),('FRESH_LAG',.1),('FRESH_LAG',.3)]:
    saved={a:getattr(S,a) for a in ['FRESH_MIN','FRESH_MARGIN','FRESH_WINDOW','FRESH_LAG']}
    if k!='default':setattr(S,k,v)
    print('%-12s %-5s'%(k,v),{n:run(fr) for n,fr in fx.items()})
    for a,b in saved.items():setattr(S,a,b)
