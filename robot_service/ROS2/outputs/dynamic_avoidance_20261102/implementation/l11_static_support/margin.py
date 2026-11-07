import sys,json,gzip,math,runpy
g=runpy.run_path('/tmp/l11/guard_l1.py');S=g['StaticSupport']
D='outputs/dynamic_avoidance_20261102/implementation/';F=D+'l1l2_static_support/fixtures/'
sets=[('rehearsal','/tmp/l1r/rehearsal_leg2.json.gz')]+[(n,F+n+'_fixture.json.gz') for n in ['static_cruise_run1','static_fix_A','static_fix_B','static_noise']]+[(n,D+n+'_fixture.json.gz') for n in ['stopped_scan','motion_opposing','motion_crossing']]
for name,path in sets:
    fr=json.load(gzip.open(path,'rt'))['frames'];tr=g['Tracker']();ss=S();out=[]
    for f in fr:
        t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']];ss.update(t,pts,tuple(f['origin']))
        tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],tuple(f['origin']))
        for q in tr.tracks:
            ss.mark(t,q,pts)
            # baseline-eligible moment (would have been promoted without L1/L1.1)
            if not q.get('_seen') and t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2:
                q['_seen']=True;fr_=ss.fresh(t,(q['x'],q['y']),pts);f_,n=ss.fraction(t,(q['x'],q['y']),pts)
                tru=f.get('truth');real=bool(tru and tru.get('present') and math.dist((q['x'],q['y']),tru['center'])<.5)
                out.append(('REAL' if real else 'other',None if fr_ is None else round(fr_,2),None if f_ is None else round(f_,2),n))
            if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and not ss.blocks(t,q):q['was_moving']=True
    print('%-18s (kind, fresh, persistent_f, n) at first eligible moment: %s'%(name,out))
