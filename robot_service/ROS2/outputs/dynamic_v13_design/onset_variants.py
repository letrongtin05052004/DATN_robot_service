"""First imminent_intersection onset per guard variant (replay, robot motion as recorded). usage: onset_variants.py <guard.py> <fixture>..."""
import sys,json,gzip,math,runpy,types
base=runpy.run_path(sys.argv[1])
def make(variant):
    g=dict(base)
    if variant=='gemini_windows':
        src=open(sys.argv[1]).read().replace('distance<2.0 and 0<t<2.2 and closest<.65','distance<2.5 and 0<t<2.6 and closest<.85')
        g=runpy._run_module_code(src,{},'<v>') if False else None
        ns={};exec(compile(src,'v','exec'),ns);g=ns
    return g
def onset(g,fx,ignore_l11=False,t_from=-1e9):
    tr=g['Tracker']();ss=g['StaticSupport']()
    for f in fx['frames']:
        t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']];o=tuple(f['origin']);b=f['beam']
        ss.update(t,pts,o,(b[0],b[1],[math.inf if v>=1e9 else v for v in b[2]]))
        tps=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],o)
        for q in tr.tracks:ss.mark(t,q,pts)
        vis=tps if ignore_l11 else [tp for tp,q in zip(tps,tr.tracks) if not ss.blocks(t,q)]
        for q in tr.tracks:
            if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and (ignore_l11 or not ss.blocks(t,q)):q['was_moving']=True
        rx,ry,yaw=f['robot'];v=f['v'];axis=f['plan_axis'];cy=None if axis is None else axis-f['map_tf'][2]
        lim,ev=g['risk_limit']((rx,ry,yaw),(v*math.cos(yaw),v*math.sin(yaw)),vis,cy)
        if t>=t_from and any(e['mode']=='imminent_intersection' for e in ev):return t
    return None
for p in sys.argv[2:]:
    fx=json.load(gzip.open(p,'rt'))
    print(p.split('/')[-1],'| current %s | gemini windows %s | ignore L1.1 block %s'%(onset(base,fx),onset(make('gemini_windows'),fx),onset(base,fx,True)))

def onset_short(g,fx,win=.4,t_from=-1e9):
    """Feasibility only: risk uses a short-window OLS velocity for fresh-evidence tracks when it is larger."""
    tr=g['Tracker']();ss=g['StaticSupport']()
    for f in fx['frames']:
        t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']];o=tuple(f['origin']);b=f['beam']
        ss.update(t,pts,o,(b[0],b[1],[math.inf if v>=1e9 else v for v in b[2]]))
        tps=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],o)
        for q in tr.tracks:ss.mark(t,q,pts)
        vis=[]
        for (x,y,vx,vy,age),q in zip(tps,tr.tracks):
            h=[p for p in q['points'] if t-p[0]<=win]
            if q.get('fresh_ok') and len(h)>=3 and h[-1][0]-h[0][0]>=.2:
                mt=sum(p[0] for p in h)/len(h);mx=sum(p[1] for p in h)/len(h);my=sum(p[2] for p in h)/len(h);den=sum((p[0]-mt)**2 for p in h)
                sx=sum((p[0]-mt)*(p[1]-mx) for p in h)/den;sy=sum((p[0]-mt)*(p[2]-my) for p in h)/den
                if math.hypot(sx,sy)>math.hypot(vx,vy):vx,vy=sx,sy
            if not ss.blocks(t,q) or q.get('fresh_ok'):vis.append((x,y,vx,vy,age))
        rx,ry,yaw=f['robot'];v=f['v'];axis=f['plan_axis'];cy=None if axis is None else axis-f['map_tf'][2]
        lim,ev=g['risk_limit']((rx,ry,yaw),(v*math.cos(yaw),v*math.sin(yaw)),vis,cy)
        if t>=t_from and any(e['mode']=='imminent_intersection' for e in ev):return t
    return None
for p in sys.argv[2:]:
    fx=json.load(gzip.open(p,'rt'));print(p.split('/')[-1],'| short-window feasibility onset',onset_short(base,fx))
