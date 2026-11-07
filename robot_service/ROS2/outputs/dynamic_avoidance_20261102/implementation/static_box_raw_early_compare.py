import pathlib,gzip,json,math,collections
out=pathlib.Path(__file__).resolve().parent
frames=json.load(gzip.open(out/'static_box_raw_frames.json.gz','rt'))
clearance=.4+math.hypot(.27,.26)
def select(tracks,t,robot):
 latched=[q for q in tracks if q.get('was_moving',False)]
 early=[q for q in tracks if not q.get('was_moving',False) and q.get('last_center')==t and len(q['history'])>=3 and math.dist((q['x'],q['y']),robot)>clearance]
 return latched,early,(latched+early)[:40]
# Latched-first cap; late retained human must survive 45 clutter candidates.
clutter=[{'x':5+i,'y':0,'last_center':0.,'history':[0]*3} for i in range(45)]
human={'x':9.,'y':9.,'was_moving':True}
assert human in select(clutter+[human],0.,(0.,0.))[2]
rows=[];early_box=[];earlier_track=[];counts=collections.Counter();total=0
for f in frames:
 t=f['sim_s'];latched,early,chosen=select(f['tracks'],t,f['robot_odom']);old=[(q['x'],q['y']) for q in latched][:40];cells=[(q['x'],q['y']) for q in chosen]
 assert all(p in cells for p in old)
 assert all(math.isfinite(v) for p in cells for v in p)
 published_early=[q for q in chosen if not q.get('was_moving',False)]
 for q in published_early:
  assert q['last_center']==t and len(q['history'])>=3
  assert math.dist((q['x'],q['y']),f['robot_odom'])>clearance
 counts[len(published_early)]+=1;total+=len(published_early)
 row={'sim_s':t,'old_count':len(old),'candidate_count':len(cells),'extra_early_count':len(published_early),'early':[{'born':q['born'],'world':q['world'],'robot_distance':math.dist((q['x'],q['y']),f['robot_odom']),'history_count':len(q['history']),'speed':q['speed'],'branch':q['match']['kind'] if q.get('match') else None} for q in published_early]}
 rows.append(row)
 for q in row['early']:
  if math.dist(q['world'],(2.,11.025))<.8:early_box.append({'sim_s':t,**q})
  if q['born']==292.1:earlier_track.append({'sim_s':t,**q})
result={'rule':'latched first; early only last_center==t, history>=3, center distance>.4+hypot(.27,.26); first 40','clearance_m':clearance,'frames':len(frames),'early_cell_frame_histogram':dict(sorted(counts.items())),'total_extra_early_cell_samples':total,'frames_with_extra_early':sum(v for k,v in counts.items() if k>0),'maximum_extra_early_per_frame':max(counts),'first_eligible_near_box':early_box[0] if early_box else None,'first_eligible_latching_track':earlier_track[0] if earlier_track else None,'all_original_body_sets_preserved':True,'cv_payload_unchanged_by_construction':True,'note':'Only pure body selection is evaluated. Tracker, original CV payload and forecasting are never modified or rerun using candidate body cells. Counts measure added early publication, not semantic identity proof. No layer/costmap or planner behavior evaluated.','per_frame':rows}
(out/'static_box_raw_early_comparison.json').write_text(json.dumps(result,indent=2))
print(json.dumps({k:v for k,v in result.items() if k!='per_frame'},indent=2))
p=out/'static_box_raw_diagnosis.md'
s=p.read_text().split('\n## OFFLINE early-publication comparison')[0];s+='''\n## OFFLINE early-publication comparison (no product edit)\n\nCorrected padded-footprint distance exclusion: `.4 + math.hypot(.27,.26)` = '''+f'{clearance:.9f}'+''' m. Select latched tracks first, then unlatched only when `last_center==t`, `len(points)>=3`, and center distance exceeds that exclusion; cap 40. No CV/forecast/tracker operation changed.\n\nFirst eligible observation near box: '''+json.dumps(result['first_eligible_near_box'])+'''. First eligible observation belonging to subsequently latched track born 292.1: '''+json.dumps(result['first_eligible_latching_track'])+'''.\n\nExtra early cells across full replay: '''+str(total)+''' cell samples over '''+str(result['frames_with_extra_early'])+''' / '''+str(len(frames))+''' frames; maximum '''+str(max(counts))+''' added cells in any frame. Per-frame added-cell histogram: '''+json.dumps(result['early_cell_frame_histogram'])+'''. These are ghost/publication-load metrics, not proof of human identity. Complete per-frame counts and distances: `static_box_raw_early_comparison.json`.\n\nAll old body sets preserved in every replay frame; original CV payload unchanged by construction. Assertions verify finite cells, exact-current center timestamps, at least three history points, exclusion radius, and a synthetic 45-clutter-plus-latched-human cap case. This checks publication timing/coverage only; no claim of safety, planner benefit, visible-return coverage, layer raster identity, or successful live navigation.\n'''
if result['first_eligible_latching_track'] and result['first_eligible_latching_track']['sim_s']<293.7:s+='Candidate is **not refuted by late eligibility**: latching track would have body coverage before 293.7. This supports only timing feasibility; static clutter remains added LETHAL geometry.\n'
else:s+='Candidate timing hypothesis **refuted for latching track**: no body eligible before latch.\n'
s+='\nCritical continuity limit: latching track is eligible only at 292.3, 292.5, 292.6, 292.7 and 292.8. At 292.8 robot distance=.803639 m; by 293.1 distance=.689298 m, inside exclusion, so early body is omitted before original latch. At 293.7 latch distance=.535862 m. Body layer TTL may briefly bridge omissions, but this selector check does not model it. Early eligibility therefore does not prove continuous box coverage or removal of near-robot onset. Seventh extra sample is body-arc track at296.0 (distance=.783423 m).\n'
p.write_text(s)
