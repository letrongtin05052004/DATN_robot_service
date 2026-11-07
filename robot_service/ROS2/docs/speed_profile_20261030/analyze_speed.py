"""Read-only speed analysis, using simulator timestamps and independent pose samples."""
import json,math,statistics,sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/'scripts'))
from long_route_metrics import percentile
run=ROOT/'run01'
trace=[json.loads(s) for s in (run/'trajectory.jsonl').read_text().splitlines()]
cmd=[json.loads(s) for s in (run/'controls.jsonl').read_text().splitlines()]
samples=[]
for a,b in zip(trace,trace[1:]):
 dt=b['sim_seconds']-a['sim_seconds']
 if not 0<dt<.3 or not a['phase'].startswith('P'):continue
 samples.append({'t':(a['sim_seconds']+b['sim_seconds'])/2,'dt':dt,'phase':a['phase'],
  'v':math.hypot(b['x']-a['x'],b['y']-a['y'])/dt,
  'w':math.remainder(b['yaw']-a['yaw'],2*math.pi)/dt})
if not samples:raise SystemExit('No trajectory samples')
start=samples[0]['t'];moving=[a for a in samples if a['v']>=.03]
summary={'units':'m/s, rad/s, simulation seconds','physical_speed_max_m_s':max(a['v'] for a in samples),
 'cmd_vel_max_m_s':max(a['linear'] for a in cmd),
 'moving_speed_median_m_s':statistics.median(a['v'] for a in moving),
 'moving_speed_p95_m_s':percentile([a['v'] for a in moving],95),
 'time_at_0_50_to_0_61_sim_s':sum(a['dt'] for a in moving if .5<=a['v']<=.61),
 'time_at_0_30_to_0_50_sim_s':sum(a['dt'] for a in moving if .3<=a['v']<.5),
 'time_moving_below_0_30_sim_s':sum(a['dt'] for a in moving if a['v']<.3),
 'note':'Bands include acceleration, corners, obstacle avoidance and goal approach; no minimum-speed guarantee.'}
(run/'speed_metrics.json').write_text(json.dumps(summary,indent=2)+'\n')
fig,ax=plt.subplots(2,1,figsize=(13,6),sharex=True)
ax[0].plot([a['t']-start for a in samples],[a['v'] for a in samples],lw=.9,label='Gazebo ground truth')
ax[0].plot([a['sim_seconds']-start for a in cmd],[a['linear'] for a in cmd],lw=.6,alpha=.6,label='Final /cmd_vel')
for y in [.3,.5,.6]:ax[0].axhline(y,ls='--',lw=.6,color='gray')
ax[0].set(ylabel='Linear speed (m/s)',ylim=(-.02,.7));ax[0].legend()
ax[1].plot([a['t']-start for a in samples],[a['w'] for a in samples],lw=.8)
ax[1].set(xlabel='Simulation time since mission start (s)',ylabel='Yaw rate (rad/s)')
for a in ax:a.grid(alpha=.2)
fig.tight_layout();fig.savefig(run/'speed_trace.png',dpi=150);plt.close(fig)
print(json.dumps(summary,indent=2))
