"""Check captured measured failure evidence; no simulation or product mutation."""
import pathlib,json
p=pathlib.Path(__file__).parents[1]/'live';d=json.loads((p/'static_speed_bag_audit.json').read_text())
for leg,v in d['legs'].items():
 rows=v['rows'];assert len(rows)==len(v['audit']['samples']);assert not v['errors']
 assert all(0<b['sim_s']-a['sim_s']<=.15 for a,b in zip(rows,rows[1:]))
 assert all(r['cmd_receipt_sim_s'] is None or 0<=r['sim_s']-r['cmd_receipt_sim_s']<=.15 for r in rows)
 proof=[(r,s) for r,s in zip(rows,v['audit']['samples']) if abs(r['x']-2)<=1.5 and 'crawl' in s['reasons'] and r['sim_s']>rows[0]['sim_s']+5 and r['goal_distance_m']>.6]
 assert proof,leg
 assert all(r['speed_mps']<.3 and s['phase'] not in ['start','goal_approach','brake','in_place_turn'] for r,s in proof)
 print(leg,'nonexempt near-box crawl samples',len(proof))
print('PASS evidence checks; measured speed verdict FAIL')
