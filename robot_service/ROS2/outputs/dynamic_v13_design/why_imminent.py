"""Explain candidate imminent frames. usage: why_imminent.py <guard> <fixture> t0 t1 [axis]"""
import sys,json,gzip,math,runpy
g=runpy.run_path(sys.argv[1]);fx=json.load(gzip.open(sys.argv[2],'rt'));t0,t1=float(sys.argv[3]),float(sys.argv[4]);ov=float(sys.argv[5]) if len(sys.argv)>5 else None
tr=g['Tracker']();ss=g['StaticSupport']();latch=g['YieldLatch']()
for f in fx['frames']:
    t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']];o=tuple(f['origin']);b=f['beam']
    ss.update(t,pts,o,(b[0],b[1],[math.inf if v>=1e9 else v for v in b[2]]))
    tps=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],o)
    for q in tr.tracks:ss.mark(t,q,pts)
    pairs=g['risk_inputs'](t,tps,tr.tracks,ss)
    for q in tr.tracks:
        if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and not ss.blocks(t,q):q['was_moving']=True
    rx,ry,yaw=f['robot'];v=f['v'];axis=ov if ov is not None else f['plan_axis'];cy=None if axis is None else axis-f['map_tf'][2]
    lim,ev=g['risk_limit']((rx,ry,yaw),(v*math.cos(yaw),v*math.sin(yaw)),[tp for tp,_ in pairs],cy)
    hold=latch.update(t,(rx,ry,yaw),cy,pairs,ev,tr.tracks)
    if t0<=t<=t1:
        for (tp,q),orig in [(p,next(x for x,qq in zip(tps,tr.tracks) if qq is p[1])) for p in pairs]:
            if math.hypot(tp[0]-rx,tp[1]-ry)>2.6:continue
            sub=tp[2:4]!=orig[2:4]
            trn=abs(-math.sin(cy)*tp[2]+math.cos(cy)*tp[3]) if cy is not None else -1
            print('%.1f age=%.2f long_v=(%.2f,%.2f) used_v=(%.2f,%.2f) onset_sub=%s fresh=%s blocked=%s was_moving=%s transverse=%.2f dist=%.2f'%(t,tp[4],orig[2],orig[3],tp[2],tp[3],sub,q.get('fresh_ok'),ss.blocks(t,q),q.get('was_moving'),trn,math.hypot(tp[0]-rx,tp[1]-ry)))
        print('   modes',[(e['mode'],e.get('latched',False),round(e.get('closest_center_m',-1),2)) for e in ev+hold])
