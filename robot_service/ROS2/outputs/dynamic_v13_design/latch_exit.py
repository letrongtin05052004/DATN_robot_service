"""Latch hold window vs person lateral position. usage: latch_exit.py <guard> <fixture> [timeout] [axis]"""
import sys,json,gzip,math,runpy
g=runpy.run_path(sys.argv[1]);fx=json.load(gzip.open(sys.argv[2],'rt'))
if len(sys.argv)>3:g['YieldLatch'].TIMEOUT=float(sys.argv[3])
ov=float(sys.argv[4]) if len(sys.argv)>4 else None
tr=g['Tracker']();ss=g['StaticSupport']();latch=g['YieldLatch']();held=[]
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
    h=latch.update(t,(rx,ry,yaw),cy,pairs,ev,tr.tracks)
    plain=any(e['mode']=='imminent_intersection' for e in ev)
    held.append((t,bool(h),plain,[round(e['lateral_m'],2) for e in h],[round(e['held_s'],1) for e in h]))
on=[x for x in held if x[1]]
if on:
    s,e=on[0][0],on[-1][0];after=[x for x in held if e<x[0]<=e+1.0]
    print('latch held %.1f..%.1f (%.1fs); lateral at last held frame %s held_s %s; plain-rule imminent in next 1s: %s'%(s,e,e-s,on[-1][3],on[-1][4],[round(x[0],1) for x in after if x[2]]))
