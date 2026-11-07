"""Plot measured encounter poses and speed; never controls ROS/Gazebo."""
import csv,json,sys,math
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Circle
root=Path(sys.argv[1]);rows=[{k:(v if k=='phase' else float(v) if v else None) for k,v in r.items()} for r in csv.DictReader((root/'trajectory.csv').open()) if r['phase']=='outbound']
if not rows:raise RuntimeError('No outbound samples')
t0=rows[0]['sim_s'];near=[r for r in rows if r['center_distance_m']<3.2];near=near or rows
fig,(ax,vax)=plt.subplots(2,1,figsize=(10,7),height_ratios=[1.4,1],layout='constrained')
ax.plot([r['x'] for r in rows],[r['y'] for r in rows],label='ADAM (Gazebo measured)',c='#1267a8',lw=2)
ax.plot([r['proxy_x'] for r in rows],[r['proxy_y'] for r in rows],label='Person (Gazebo measured)',c='#ce7a13',lw=2)
closest=min(rows,key=lambda r:r['clearance_m']);c,s=math.cos(closest['yaw']),math.sin(closest['yaw'])
verts=[(closest['x']+c*u-s*v,closest['y']+s*u+c*v) for u,v in [(.27,.26),(.27,-.26),(-.27,-.26),(-.27,.26)]]
ax.add_patch(Polygon(verts,color='#1267a8',alpha=.25));ax.add_patch(Circle((closest['proxy_x'],closest['proxy_y']),.25,color='#ce7a13',alpha=.3))
ax.set_xlim(min(r['x'] for r in near)-.6,max(r['x'] for r in near)+.6);ax.set_ylim(9.4,12.4);ax.set_aspect('equal',adjustable='box');ax.grid(alpha=.25);ax.legend(loc='upper left');ax.set_ylabel('world Y (m)');ax.set_xlabel('world X (m)')
ax.set_title(f"{root.parent.name}/{root.name} | measured minimum human gap {closest['clearance_m']*100:.1f} cm")
vax.plot([r['sim_s']-t0 for r in rows],[r['speed_mps'] for r in rows],c='#1267a8',label='Actual speed from odometry')
for a,b in zip(rows,rows[1:]):
 if a['proxy_active']:vax.axvspan(a['sim_s']-t0,b['sim_s']-t0,color='#ce7a13',alpha=.06,lw=0)
 if a['center_distance_m']<2.5 and a['speed_mps']<.03:vax.axvspan(a['sim_s']-t0,b['sim_s']-t0,color='red',alpha=.25,lw=0)
vax.set_xlabel('Simulation seconds from outbound start');vax.set_ylabel('Speed (m/s)');vax.grid(alpha=.25);vax.set_ylim(-.02,.65);vax.legend();vax.set_title('Orange: person moving; red: ADAM <0.03 m/s within 2.5 m')
fig.savefig(root/'encounter.png',dpi=150);plt.close(fig)
