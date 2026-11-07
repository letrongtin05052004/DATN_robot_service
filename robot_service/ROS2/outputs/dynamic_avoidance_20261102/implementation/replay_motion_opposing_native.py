"""Outputs-only replay of seq518 logged master raster, no ROS/perception replay."""
import ast, itertools, json, math, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
# Reuse the previously reviewed exact integer LineIterator function, without its IO.
old = ast.parse((ROOT/'implementation/replay_costdiag_boundary.py').read_text())
fn = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == 'line')
exec(compile(ast.Module(body=[fn], type_ignores=[]), '<reviewed-line-iterator>', 'exec'))
log = (ROOT/'live/launch_far_cruise.log').read_text()
start = log.index('COSTDIAG FAIL_HEADER seq=518 ')
end = log.index('COSTDIAG FAIL_HEADER seq=519 ', start)
block = log[start:end]
ox, oy, res = map(float, re.search(r'MAP_META origin=\(([^,]+),([^\)]+)\) res=([\d.]+)', block).groups())
def boundary(poly):
    q = [(int((x-ox)/res), int((y-oy)/res)) for x,y in poly]
    return [set(line(a,b)) for a,b in zip(q,q[1:]+q[:1])]
results = []
for m in re.finditer(r'RASTER label=(\w+) win=\[([^]]+)\] span=\((\d+),(\d+)\) clipped=(\d+) poly=(\[\[.*?\]\]) hex=([0-9a-f]+)', block):
    label,win,w,h,clip,poly,data = m.groups()
    win=list(map(int,win.split(','))); w=int(w); h=int(h); poly=json.loads(poly); data=bytes.fromhex(data)
    assert len(data)==w*h and int(clip)==0
    raster={(win[0]+i%w,win[2]+i//w):v for i,v in enumerate(data)}
    edges=boundary(poly); walk=set.union(*edges)
    assert walk <= raster.keys()
    hits=sorted(c for c in walk if raster[c]==254)
    variants=[]
    for signs in itertools.product([-1,1],repeat=8):
        pp=[[v+signs[2*i+j]*.00050001 for j,v in enumerate(p)] for i,p in enumerate(poly)]
        ww=set.union(*boundary(pp)); assert ww<=raster.keys()
        variants.append(sorted(c for c in ww if raster[c]==254))
    results.append(dict(label=label,polygon=poly,boundary_cells=len(walk),footprint_score=max(raster[c] for c in walk),lethal_hits=hits,hit_centers=[[round(ox+(x+.5)*res,6),round(oy+(y+.5)*res,6)] for x,y in hits],edge_hits=[sorted(e & set(hits)) for e in edges],rounding256=dict(colliding_variants=sum(bool(v) for v in variants),hit_cells=sorted(set(c for v in variants for c in v)))))
c=next(c for c in json.loads((ROOT/'live/leg_v2_motion_capture/report.json').read_text())['cases'] if c['case']=='opposing')
metrics={k:v for k,v in c['metrics'].items() if not isinstance(v,(dict,list))}
states=json.loads((ROOT/'live/leg_v2_motion_capture/opposing/speed_guard_states.json').read_text())
body_evidence=[]
for r in states:
    if 1912.1<=r['sim_s']<=1912.3:
        body_evidence.append(dict(sim_s=r['sim_s'],bodies=[dict(center=p,distance_to_hit=math.hypot(p[0]-2.725,p[1]+.075),inside_radius_0_4=math.hypot(p[0]-2.725,p[1]+.075)<=.4) for p in r['observed_bodies']]))
output=dict(body_evidence=body_evidence,source_log='live/launch_far_cruise.log',seq=518,sim_time=1912.274,origin=[ox,oy],resolution=res,method='Reviewed replay_costdiag_boundary.py line() AST; installed nav2_util LineIterator integer stepping, endpoints included; master raster only',header=block.splitlines()[0],preceding_body_log=log[:start].split('ADAM predict active:')[-1].splitlines()[0],case_status=c['status'],metrics=metrics,results=results)
(ROOT/'implementation/motion_opposing_native_replay.json').write_text(json.dumps(output,indent=2)+'\n')
print(json.dumps(output,indent=2))
