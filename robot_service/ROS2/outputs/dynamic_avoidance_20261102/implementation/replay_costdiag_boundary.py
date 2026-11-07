"""Offline only: reproduce native grid boundary walk; never changes ROS costmap."""
import itertools,json,math,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
log=(ROOT/'live/launch_costdiag_base.log').read_text()
meta=re.search(r'MAP_META origin=\(([^,]+),([^\)]+)\) res=([\d.]+)',log)
ox,oy,res=map(float,meta.groups())
# Same integer LineIterator stepping as installed nav2_util header, endpoints included.
def line(a,b):
 x,y=a;dx=abs(b[0]-x);dy=abs(b[1]-y);sx=1 if b[0]>=x else -1;sy=1 if b[1]>=y else -1
 if dx>=dy:inc1=(0,sy);inc2=(sx,0);den=dx;num=dx//2;add=dy;n=dx
 else:inc1=(sx,0);inc2=(0,sy);den=dy;num=dy//2;add=dx;n=dy
 for _ in range(n+1):
  yield x,y
  num+=add
  if num>=den:num-=den;x+=inc1[0];y+=inc1[1]
  x+=inc2[0];y+=inc2[1]
def cells(poly):return [(int((x-ox)/res),int((y-oy)/res)) for x,y in poly]
def boundary(poly):
 q=cells(poly)
 return set(c for a,b in zip(q,q[1:]+q[:1]) for c in line(a,b))
assert list(line((0,0),(3,1)))==[(0,0),(1,0),(2,1),(3,1)]
results=[]
for m in re.finditer(r'RASTER label=(\w+) win=\[([^]]+)\] span=\((\d+),(\d+)\) clipped=(\d+) poly=(\[\[.*?\]\]) hex=([0-9a-f]+)',log):
 label,win,w,h,clip,poly,data=m.groups();win=list(map(int,win.split(',')));w=int(w);h=int(h);poly=json.loads(poly);data=bytes.fromhex(data)
 assert len(data)==w*h and int(clip)==0
 raster={(win[0]+i%w,win[2]+i//w):v for i,v in enumerate(data)}
 walk=boundary(poly);assert walk<=raster.keys()
 hits=sorted(c for c in walk if raster[c]==254)
 upper={c for c,v in raster.items() if v==254 and oy+(c[1]+.5)*res>.6}
 lower={c for c,v in raster.items() if v==254 and oy+(c[1]+.5)*res<0}
 without_upper=max(253 if c in upper else raster[c] for c in walk)
 perturb=[]
 for signs in itertools.product([-1,1],repeat=8):
  pp=[[v+signs[2*i+j]*.00050001 for j,v in enumerate(p)] for i,p in enumerate(poly)]
  ww=boundary(pp);assert ww<=raster.keys();hh=[c for c in ww if raster[c]==254]
  perturb.append((bool(hh),all(c in upper for c in hh),max(253 if c in upper else raster[c] for c in ww)))
 result=dict(label=label,boundary_cells=len(walk),footprint_score=max(raster[c] for c in walk),lethal_hits=hits,hit_centers=[[round(ox+(x+.5)*res,6),round(oy+(y+.5)*res,6)] for x,y in hits],all_hits_upper=all(c in upper for c in hits),lower_hits=len(walk&lower),diagnostic_upper254_to253_score=without_upper,rounding_256_variants=dict(collision_count=sum(v[0] for v in perturb),all_hits_upper=all(v[1] for v in perturb),max_upperremoved_score=max(v[2] for v in perturb)))
 results.append(result)
 if label.startswith('REP'):assert hits and all(c in upper for c in hits) and not(walk&lower) and without_upper<254 and all(a and b and c<254 for a,b,c in perturb)
 else:assert not hits and max(raster[c] for c in walk)==253
print(json.dumps(results,indent=2))
(ROOT/'implementation/costdiag_boundary_replay.json').write_text(json.dumps(results,indent=2)+'\n')
