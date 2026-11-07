import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))
from grand_tour_scenario import generate_scenario
from grand_tour_metrics import audit_grand_tour, polygon_distance


@pytest.mark.parametrize('round_id', [1, 2])
def test_d2_spawn_midway_between_fixed_boxes(round_id):
    sc = generate_scenario(round_id)
    actor = next(a for a in sc['actors'] if a['id'] == 'D2')
    assert actor['waypoints'][0][1:3] == [-2.0, 11.025]


@pytest.mark.parametrize('round_id', [1, 2, 3])
def test_final_home_has_no_short_approach_checkpoint(round_id):
    sc = generate_scenario(round_id)
    assert not any('HomeApproach' in cp['name'] for cp in sc['checkpoints'])
    assert sc['checkpoints'][-1]['x'] == 8.0
    assert sc['checkpoints'][-1]['y'] == 10.5


def test_empty_evidence_cannot_pass_contacts(tmp_path):
    audit = audit_grand_tour(tmp_path, generate_scenario(1))
    assert not audit['m2_contacts_pass']
    assert not audit['overall_pass']


def test_trigger_and_clear_events_without_measured_people_are_invalid(tmp_path):
    sc = generate_scenario(1)
    events = [{'kind': kind, 'id': a['id'], 'sim_seconds': t}
              for a in sc['actors']
              for kind, t in [('actor_triggered', 1.0), ('actor_cleared', 4.0)]]
    (tmp_path / 'events.jsonl').write_text('\n'.join(json.dumps(e) for e in events))
    assert not audit_grand_tour(tmp_path, sc)['event_valid_pass']


def test_checkpoint_count_does_not_accept_duplicate_names(tmp_path):
    sc = generate_scenario(1)
    cp = {'name': sc['checkpoints'][-1]['name'], 'success': True,
          'error_world': {'distance_xy_cm': 1.0,
                          'delta_position_cm': {'x': 1.0, 'y': 0.0}}}
    (tmp_path / 'result.json').write_text(json.dumps({
        'status': 'COMPLETED', 'checkpoints': [cp] * len(sc['checkpoints'])}))
    assert not audit_grand_tour(tmp_path, sc)['m1_checkpoints_pass']


@pytest.mark.parametrize('error,expected', [(9.99, True), (10.01, False)])
def test_home_radial_threshold_is_mandatory(tmp_path, error, expected):
    sc = generate_scenario(1)
    result = {'status': 'COMPLETED', 'contacts': 0, 'recoveries': 0,
              'checkpoints': [{'name': c['name'], 'success': True,
                  'error_world': {'distance_xy_cm': error,
                      'delta_position_cm': {'x': error, 'y': 0.0}}}
                  for c in sc['checkpoints']]}
    (tmp_path / 'result.json').write_text(json.dumps(result))
    assert audit_grand_tour(tmp_path, sc)['m1_checkpoints_pass'] is expected


def test_overlapping_boxes_have_zero_clearance():
    a = [(0, 0), (2, 0), (2, 2), (0, 2)]
    b = [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5)]
    assert polygon_distance(a, b) == 0.0


@pytest.mark.parametrize('case', ['after_window', 'half_width'])
def test_person_safety_covers_full_presence_and_actual_width(tmp_path, case):
    sc = generate_scenario(1)
    events = [{'kind': kind, 'id': a['id'], 'sim_seconds': t}
              for a in sc['actors'] for kind, t in
              [('actor_triggered', .1), ('actor_cleared', 1.)]]
    (tmp_path / 'events.jsonl').write_text('\n'.join(json.dumps(e) for e in events))
    rows = []
    for i in range(161):
        t = i * .05
        people = {a['id']: {'sim_s': t, 'x': 3., 'y': 11.025,
                  'active': 1, 'done': 0, 'contact_available': 1,
                  'robot_contacts': 0} for a in sc['actors']}
        if case == 'half_width':
            # Actual half-width .265 + radius .25 + clearance .099 = .614.
            people['D1'].update(x=0., y=11.025 + .614)
        elif t > 7.05:
            people['D1'].update(x=0., y=11.025)
        rows.append({'sim_seconds': t, 'x': 0., 'y': 11.025, 'yaw': 0.,
                     'v': .55, 'w': 0., 'pose_frame': 'world', 'actors': people})
    (tmp_path / 'trajectory.jsonl').write_text('\n'.join(json.dumps(r) for r in rows))
    audit = audit_grand_tour(tmp_path, sc)
    assert audit['details']['m2']['min_person_clearance_m'] < .10
    assert not audit['m2_contacts_pass']
