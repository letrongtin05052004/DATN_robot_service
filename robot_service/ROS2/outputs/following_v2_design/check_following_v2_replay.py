"""Case 3 v2 gate: replay the production guard chain (tracker -> StaticSupport -> risk_inputs -> risk_limit -> YieldLatch
-> FollowingHeadway) with the static map from the pgm.  usage:
  python3 -I check_following_v2_replay.py <baseline_guard> <candidate_guard> <fixture_dir> <ROS2_root>
Pre-registered expectations
 F  fidelity: required only for bags recorded by the baseline guard (5c386bd6): official_following_run_latched_1.
    Older Case 3 bags were recorded by superseded guards with no surviving copy (reported, not gated).
 N  no_gap (true gap 0.95 m): candidate NEVER enters headway_passing
 H  headway_v1 (gap ok): candidate enters headway_passing at least once
 C  run_1 / latched_1: candidate has no passing<->stopped_behind chatter (<= 2 such transitions) and NO headway 0.001
    while |lat| >= 0.60 (side by side)
 R  regression on v1.9 bags (Case 1 opposing, Case 2 crossing): candidate limit == v1.9 chain (headway disabled) on EVERY
    frame and no headway_* mode at all"""
import sys,json,gzip,math,runpy,pathlib,collections,inspect
import numpy as np
from PIL import Image
B=runpy.run_path(sys.argv[1]);C=runpy.run_path(sys.argv[2]);d=pathlib.Path(sys.argv[3]);root=pathlib.Path(sys.argv[4])
img=np.array(Image.open(root/'src/adam_bringup/maps/iuh_x03_measured.pgm'));H,W=img.shape;RES=.05;OX,OY=-22.,-20.
def occ_factory(f):
    mx,my,ma=f['map_tf'];c,s=math.cos(ma),math.sin(ma)
    def occ(x,y):
        wx=mx+c*x-s*y;wy=my+s*x+c*y;i=math.floor((wx-OX)/RES);j=math.floor((wy-OY)/RES)
        if not(0<=i<W and 0<=j<H):return True
        v=img[H-1-j,i];return v<128 or (128<=v<=250)   # occupied or unknown
    return occ
def run(g,fx,headway=True):
    tr=g['Tracker']();ss=g['StaticSupport']();latch=g['YieldLatch']();hw=g['FollowingHeadway']() if headway and 'FollowingHeadway' in g else None
    takes_gap=hw is not None and 'free_gap' in inspect.signature(hw.update).parameters;out=[]
    for f in fx['frames']:
        t=f['sim_s'];pts=[None if p is None else tuple(p) for p in f['points']];o=tuple(f['origin']);b=f['beam']
        ss.update(t,pts,o,(b[0],b[1],[math.inf if v>=1e9 else v for v in b[2]]))
        tps=tr.update(t,[tuple(p) for p in f['candidates']],[tuple(p) for p in f['retention_points']],o)
        for q in tr.tracks:ss.mark(t,q,pts)
        pairs=g['risk_inputs'](t,tps,tr.tracks,ss)
        for q in tr.tracks:
            if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2 and not ss.blocks(t,q):q['was_moving']=True
        rx,ry,yaw=f['robot'];v=f['v'];axis=f['plan_axis'];cy=None if axis is None else axis-f['map_tf'][2]
        lim,ev=g['risk_limit']((rx,ry,yaw),(v*math.cos(yaw),v*math.sin(yaw)),[tp for tp,_ in pairs],cy)
        hold=latch.update(t,(rx,ry,yaw),cy,pairs,ev,tr.tracks)
        if hold:lim=.001 if lim==0 else min(lim,.001);ev=ev+hold
        if hw is not None:
            if takes_gap:
                occ=occ_factory(f);hl,he=hw.update(t,(rx,ry,yaw),v,cy,pairs,tr.tracks,lambda px,py,a:g['corridor_free_gaps'](px,py,a,occ))
            else:hl,he=hw.update(t,(rx,ry,yaw),v,cy,pairs,tr.tracks)
            if hl is not None:lim=hl if lim==0 else min(lim,hl);ev=ev+he
        out.append((t,lim,ev))
    return out,hw
def modes(r):return collections.Counter(e['mode'] for _,_,ev in r for e in ev)
def states(r):
    seq=[];prev=None
    for t,l,ev in r:
        hs=[e for e in ev if str(e['mode']).startswith('headway_')]
        st=(hs[0].get('state') or hs[0]['mode']) if hs else None
        if st!=prev:seq.append((t,st))
        prev=st
    return seq
def chatter(seq):
    n=0
    for (t1,a),(t2,b) in zip(seq,seq[1:]):
        if {a,b}=={'passing','stopped_behind'} and t2-t1<3.:n+=1
    return n
def beside_brakes(r):return [round(t,1) for t,l,ev in r for e in ev if str(e['mode']).startswith('headway_follow') and e.get('limit_mps')==.001 and abs(e.get('lat_m',0))>=.60]
ok=True
for name in ('following_dry_run_no_gap_v1','following_dry_run_headway_v1','following_official_following_run_1','following_official_following_run_latched_1','following_official_following_run_2'):
    p=d/f'{name}.json.gz'
    if not p.exists():print('MISSING',name);ok=False;continue
    fx=json.load(gzip.open(p,'rt'));b,_=run(B,fx);c,hwc=run(C,fx)
    rec=collections.Counter(e['mode'] for s in fx['guard_states'] for e in s.get('risk',[]))
    fid=modes(b)==rec
    cm=modes(c);sc=states(c);sb=states(b)
    if 'no_gap' in name:good=cm.get('headway_passing',0)==0
    elif 'headway_v1' in name:good=cm.get('headway_passing',0)>0
    else:good=chatter(sc)<=2 and not beside_brakes(c)
    good=good and (fid or 'latched_1' not in name);ok&=good
    print('%-5s %-44s fidelity=%s passing base=%d cand=%d chatter base=%d cand=%d beside_0.001 base=%s cand=%s exits=%s'%(
      'PASS' if good else 'FAIL',name,fid,modes(b).get('headway_passing',0),cm.get('headway_passing',0),chatter(sb),chatter(sc),
      beside_brakes(b)[:3],beside_brakes(c)[:3],[(round(t,1),r) for t,r,*_ in hwc.exits][:4]))
for name in ('v19_opposing','v19_crossing_run1','v19_crossing_run3'):
    p=d/f'{name}.json.gz'
    if not p.exists():print('MISSING',name);ok=False;continue
    fx=json.load(gzip.open(p,'rt'));v19,_=run(C,fx,headway=False);c,_=run(C,fx)
    rec=collections.Counter(e['mode'] for s in fx['guard_states'] for e in s.get('risk',[]))
    fid=modes(v19)==rec
    imm=lambda r:[round(t,2) for t,l,ev in r if any(str(e['mode']).startswith('imminent') for e in ev)]
    hwm=sum(v for k,v in modes(c).items() if k.startswith('headway_'))
    diff=[round(a[0],1) for a,b2 in zip(v19,c) if abs(a[1]-b2[1])>1e-9]
    good=fid and imm(v19)==imm(c) and hwm==0 and not diff
    ok&=good
    print('%-5s %-44s fidelity(v1.9 chain)=%s imminent v19=%d cand=%d headway_modes_cand=%d limit_diff_frames=%s'%('PASS' if good else 'FAIL',name,fid,len(imm(v19)),len(imm(c)),hwm,diff[:5]))
print('FOLLOWING_V2_REPLAY_PASS' if ok else 'FOLLOWING_V2_REPLAY_FAIL');sys.exit(0 if ok else 1)
