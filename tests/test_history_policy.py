from app.scoring import VERSION
import json
import pytest
from app import storage
from app.main import match_summary
from app.history_policy import eligible_info
from app.scoring import score_player
from test_scoring import game


@pytest.mark.parametrize('queue,duration,expected', [(420,179,False),(420,180,True),(440,181,True),(450,1800,True),(400,1800,True),(490,1800,True),(480,1800,True),(430,1800,True),(2400,1800,True),(1700,1800,False)])
def test_tracked_duration_boundary(queue, duration, expected):
    info = game()
    info.update(queueId=queue, gameDuration=duration)
    assert eligible_info(info) is expected
    raw = {'metadata': {'matchId': 'EU_test'}, 'info': info}
    assert (match_summary(raw, 'p0') is not None) is expected


def test_remake_flag_and_three_minute_score():
    info = game()
    info['gameDuration'] = 180
    assert score_player(info, info['participants'][0])['value'] is not None
    info['participants'][0]['gameEndedInEarlySurrender'] = True
    assert not eligible_info(info)
    assert score_player(info, info['participants'][0])['value'] is None


def test_storage_rejects_excluded_and_migration_removes_old_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, 'DB', tmp_path / 'history.sqlite3')
    good = {'id': 'good', 'queue': 420, 'duration': 180, 'playedAt': 1}
    bad = {'id': 'bad', 'queue': 1700, 'duration': 1200, 'playedAt': 2}
    short = {'id': 'short', 'queue': 440, 'duration': 179, 'playedAt': 3}
    assert storage.save_match('me', good)
    assert not storage.save_match('me', bad)
    assert not storage.save_match('me', short)
    with storage.connect() as db:
        for match in (bad, short):
            db.execute('INSERT INTO matches VALUES (?,?,?,?)', ('me', match['id'], match['playedAt'], json.dumps(match)))
    storage.save_state('me', {'offset':100,'recent_offset':20,'exhausted':True,'paused':True,'target':200,'end':1000})
    assert storage.apply_history_policy() == 2
    assert [m['id'] for m in storage.matches('me')] == ['good']
    state = storage.state('me')
    assert state['offset'] == 0 and not state['exhausted']
    assert state['paused'] and state['target'] == 200
    state['offset'] = 20
    storage.save_state('me', state)
    assert storage.apply_history_policy() == 0
    assert storage.state('me')['offset'] == 20


def test_existing_scores_are_recalculated_without_mixing_versions(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, 'DB', tmp_path / 'scores.sqlite3')
    info = game()
    raw = {'metadata': {'matchId': 'old'}, 'info': info}
    summary = match_summary(raw, 'p0')
    summary.update(score=99, scoreVersion='1')
    storage.save_match('me', summary)
    storage.detail('me', 'old', {'raw': raw, 'puuid': 'p0'})
    storage.save_match('me', {**summary, 'id': 'no-detail'})
    storage.apply_history_policy()
    saved = {m['id']: m for m in storage.matches('me')}
    assert saved['old']['score'] == score_player(info, info['participants'][0])['value']
    assert saved['old']['scoreVersion'] == VERSION
    assert saved['no-detail']['score'] is None
    assert saved['no-detail']['scoreVersion'] == VERSION


def test_mixed_history_filters(tmp_path, monkeypatch):
    from app.main import QUEUES
    monkeypatch.setattr(storage, 'DB', tmp_path / 'mixed.sqlite3')
    for queue in (420, 440, 400, 430, 480, 490, 450, 2400):
        storage.save_match('me', {'id': str(queue), 'queue': queue, 'duration': 900, 'playedAt': queue})
    storage.save_state('me', {'historyPolicy': 2, 'offset': 80, 'exhausted': True})
    assert storage.apply_history_policy() == 0
    assert storage.state('me')['offset'] == 0
    def queues(key):
        return {m['queue'] for m in storage.matches('me', QUEUES[key])}
    assert queues('all') == {420, 440}
    assert queues('normal') == {400, 430, 480, 490}
    assert queues('aram') == {450}
    assert queues('mayhem') == {2400}
    assert len(queues('any')) == 8
    assert storage.timeline_inventory('me')['total'] == 2
