"""Trace the crossing person's track through the production chain. usage: trace_crossing.py <guard.py> <fixture> [t_from t_to]"""
import sys,json,gzip,math,runpy,collections
g=runpy.run_path(sys.argv[1]);fx=json.load(gzip.open(sys.argv[2],'rt'))
tf=float(sys.argv[3]) if len(sys.argv)>3 else -1e9;tt=float(sys.argv[4]) if len(sys.argv)>4 else 1e9
tr=g['Tracker']();ss=g['StaticSupport']();out=[]
def to_map(f,x,y):
    mx,my,ma=f['map_tf'];return mx+math.cos(ma)*x-math.sin(ma)*y,my+math.sin(ma)*x+math.cos(ma)*y
for f in fx['frames']:
    t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']];o=tuple(f['origin']);b=f['beam']
    ss.update(t,pts,o,(b[0],b[1],[math.inf if v>=1e9 else v for v in b[2]]))
    tps=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],o)
    for q in tr.tracks:ss.mark(t,q,pts)
    vis=[tp for tp,q in zip(tps,tr.tracks) if not ss.blocks(t,q)]
    for q in tr.tracks:
        if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and not ss.blocks(t,q):q['was_moving']=True
    rx,ry,yaw=f['robot'];v=f['v'];axis=f['plan_axis'];cy=None if axis is None else axis-f['map_tf'][2]
    lim,ev=g['risk_limit']((rx,ry,yaw),(v*math.cos(yaw),v*math.sin(yaw)),vis,cy)
    if tf<=t<=tt:
        rm=to_map(f,rx,ry)
        for (x,y,vx,vy,age),q in zip(tps,tr.tracks):
            mx,my=to_map(f,x,y)
            if not(5.2<mx<6.3 and 9.9<my<12.3):continue
            trn=abs(-math.sin(cy)*vx+math.cos(cy)*vy) if cy is not None else float('nan')
            out.append((t,round(mx,2),round(my,2),round(age,2),round(math.hypot(vx,vy),2),round(trn,2),ss.blocks(t,q),q.get('static_seen',False),q.get('fresh_ok'),round(math.dist(rm,(mx,my)),2),[e['mode'][:12] for e in ev],round(lim,3)))
print(' t     track_map     age  spd  trans blocked static fresh  dist  modes  limit')
for o in out:print(o)
rec=[(round(s['sim_s'],1),[e['mode'][:12] for e in s['risk']]) for s in fx['guard_states'] if tf<=s['sim_s']<=tt and s['risk']]
print('RECORDED guard:',rec[:8])
