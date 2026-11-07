"""Run a reviewed acoustic manifest serially; stop on first failed case."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('manifest', type=Path)
parser.add_argument('--start-attempt', type=int, required=True)
parser.add_argument('--rounds', type=int, default=1)
parser.add_argument('--same-session', action='store_true')
parser.add_argument('--collect-failures', action='store_true')
args = parser.parse_args()
assert args.rounds > 0 and args.start_attempt > 0
cases = json.loads(args.manifest.read_text())
assert isinstance(cases, list) and cases
for case in cases:
    assert re.fullmatch(r'[A-Za-z0-9_-]{1,60}', case['id']), case
    assert isinstance(case['question'], str) and 0 < len(case['question']) <= 1000
    assert isinstance(case['stt_terms'], list) and case['stt_terms']
    assert all(isinstance(term, str) and term.strip() for term in case['stt_terms'])
    assert isinstance(case['answer_patterns'], list) and case['answer_patterns']
    for pattern in case['answer_patterns']:
        re.compile(pattern)

evidence = ROOT/'.ai-flow/artifacts/checklist_closure_20261027'/f'matrix_{args.start_attempt}'
evidence.mkdir(exist_ok=False)
(evidence/'manifest.json').write_text(json.dumps(cases, ensure_ascii=False, indent=2))
results = []
session_id = None
attempt = args.start_attempt
for round_number in range(1, args.rounds+1):
    for case in cases:
        parent = case.get('only_after_clarification')
        if parent:
            if args.collect_failures and results and results[-1].get('verdict') != 'PASS':
                continue
            assert results and results[-1]['id'] == parent, 'Correction stage needs its declared parent'
            if results[-1].get('disposition') != 'clarification':
                continue
        cmd = [sys.executable, '-u', str(ROOT/'tools/synthetic_adam_e2e.py'),
               'cloud', '--attempt', str(attempt), '--keep-session',
               '--expected-provider', case.get('expected_provider', 'any'),
               '--pronunciation', case.get('pronunciation', 'catalog'),
               '--question', case['question'], '--stt-terms', *case['stt_terms']]
        required_parent = parent or case.get('review_same_session_as')
        if required_parent or (args.same_session and results):
            assert results and (not required_parent or results[-1]['id'] == required_parent)
            previous_turns = results[-1].get('turn_ids', [])
            assert len(previous_turns) == 1, 'Dependent case needs one actual preceding turn ID'
            cmd += ['--previous-turn-id', previous_turns[0]]
        cmd += ['--noise', case.get('noise', 'quiet'), '--snr-db', str(case.get('snr_db', 15))]
        if case.get('allow_clarification', False):
            cmd += ['--allow-clarification']
        if case.get('expect_clarification', False):
            cmd += ['--expect-clarification']
        for pattern in case['answer_patterns']:
            cmd += ['--answer-pattern', pattern]
        for retry_idx in range(3):
            with (evidence/f'{attempt}_{case["id"]}.log').open('w') as handle:
                process = subprocess.run(cmd, stdout=handle, stderr=subprocess.STDOUT,
                                         cwd=ROOT, timeout=420)
            path = ROOT/f'.ai-flow/artifacts/synthetic_e2e_20261027/cloud_{attempt}/result.json'
            rf_path = ROOT/f'.ai-flow/artifacts/synthetic_e2e_20261027/cloud_{attempt}/readiness_failure.json'
            if not path.exists():
                if retry_idx < 2:
                    import time
                    time.sleep(3)
                    continue
            break
        result = json.loads(path.read_text()) if path.exists() else {'verdict':'CHANGES_REQUIRED', 'error':'No result file'}
        result.update({'id':case['id'], 'round':round_number, 'attempt':attempt})
        if args.same_session:
            ids = result.get('session_ids', [])
            if session_id is None and len(ids)==1:
                session_id = ids[0]
            if ids != [session_id] or session_id is None:
                result['verdict'] = 'CHANGES_REQUIRED'
                result['session_continuity_error'] = {'expected':session_id, 'actual':ids}
        if required_parent and result.get('session_ids') != results[-1].get('session_ids'):
            result['verdict'] = 'CHANGES_REQUIRED'
            result['correction_session_error'] = True
        results.append(result)
        (evidence/'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
        print(round_number, case['id'], result['verdict'], result.get('answer', ''), flush=True)
        if process.returncode or result['verdict'] != 'PASS':
            if not args.collect_failures:
                raise SystemExit(f'Failed {case["id"]}; raw evidence retained at {path.parent}')
        attempt += 1
failed = [r['id'] for r in results if r['verdict'] != 'PASS']
if failed:
    raise SystemExit(f'CHANGES_REQUIRED: {len(failed)}/{len(results)} failed: {failed}')
print(f'PASS: {len(results)} acoustic cases', flush=True)
