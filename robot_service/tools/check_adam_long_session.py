"""Real Pi acoustic session: goodbye, >100 turns, exact recall, goodbye, isolation."""
import ast
import argparse
import json
from pathlib import Path
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'AI ADAM'))
from src.database_schema import normalize_search_text

OUT = ROOT/'.ai-flow/artifacts/checklist_closure_20261027'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--start-attempt', type=int, default=2000)
BASE = parser.parse_args().start_attempt
assert BASE > 0

def run(cases, attempt, same_session=False):
    manifest = OUT/f'long_stage_{attempt}.json'
    assert not manifest.exists(), 'Preserve previous trial evidence'
    manifest.write_text(json.dumps(cases, ensure_ascii=False, indent=2))
    cmd = [sys.executable, '-u', str(ROOT/'tools/run_adam_acoustic_matrix.py'),
           str(manifest), '--start-attempt', str(attempt)]
    if same_session:
        cmd += ['--same-session']
    subprocess.run(cmd, cwd=ROOT, check=True)
    return json.loads((OUT/f'matrix_{attempt}/results.json').read_text())

def inactive():
    with urllib.request.urlopen('http://127.0.0.1:8008/status', timeout=5) as response:
        assert not json.load(response)['conversation_active'], 'Goodbye did not end session'

farewell = [{'id':'goodbye', 'question':'Adam ơi, tạm biệt.',
             'stt_terms':['tạm biệt'], 'answer_patterns':['(?i)chào|gặp lại|tạm biệt'],
             'expected_provider':'any', 'pronunciation':'plain'}]
run(farewell, BASE)
inactive()
results = run(json.loads((OUT/'matrix_long_session.json').read_text()), BASE+1, True)
assert len(results) == 103
sid = results[0]['session_ids']
assert len(sid) == 1 and all(r['session_ids'] == sid for r in results)
first_log = (ROOT/f'.ai-flow/artifacts/synthetic_e2e_20261027/cloud_{BASE+1}/target_backend.log').read_text()
first_query = ast.literal_eval(next(line.split('accepted:', 1)[1].strip()
    for line in first_log.splitlines() if line.startswith('[Voice STT] voice_query accepted:')))
assert normalize_search_text(first_query) in normalize_search_text(results[-2]['answer']), 'First user question not recalled verbatim'
assert normalize_search_text(results[-3]['answer']) in normalize_search_text(results[-1]['answer']), 'Latest non-recall assistant answer not recalled verbatim'
run(farewell, BASE+104)
inactive()
probe = [{'id':'new_session_recall', 'question':'Adam ơi, câu đầu tiên tôi hỏi là gì?',
          'stt_terms':['đầu tiên','hỏi'], 'answer_patterns':['(?i)chưa có nội dung phù hợp trong phiên hiện tại'],
          'expected_provider':'any', 'pronunciation':'plain'}]
fresh = run(probe, BASE+105)[0]
assert len(fresh['session_ids']) == 1 and fresh['session_ids'] != sid, 'New session not isolated'
result = {'verdict':'PASS', 'session_ids':sid, 'accepted_same_session_turns':len(results),
          'new_session_ids':fresh['session_ids'], 'first_user_verbatim':True,
          'latest_assistant_verbatim':True, 'spoken_goodbye_reset':True,
          'scope':'Real Pi speaker/mic; long RAM transcript recall and fresh-session isolation'}
(OUT/'long_session_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False), flush=True)
