"""Read-only Prometheus exporter for the configured main account's saved history.

Run: python -m uvicorn app.metrics:app --host 127.0.0.1 --port 8010
"""
import json
import sqlite3
from contextlib import closing
from urllib.parse import quote

import httpx
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import Response

from . import storage
from .history_policy import QUEUES, eligible_summary

app = FastAPI(title='Rift Journal metrics', docs_url=None, redoc_url=None)


def render_metrics(player, matches, profile=None):
    lines = []

    def gauge(name, help_text, values):
        name = 'lol_' + name
        lines.extend([f'# HELP {name} {help_text}', f'# TYPE {name} gauge'])
        for labels, value in values:
            if value is not None:
                labels = {'player': player, **labels}
                label_text = ','.join(f'{k}={json.dumps(str(v), ensure_ascii=False)}' for k, v in labels.items())
                lines.append(f'{name}{{{label_text}}} {float(value)}')

    groups = [({'queue': name}, [m for m in matches if m['queue'] in ids])
              for name, ids in QUEUES.items()]
    gauge('saved_games', 'Number of imported matches; not lifetime games.', [(l, len(ms)) for l, ms in groups])
    gauge('win_rate_percent', 'Win percentage over imported matches.', [(l, 100 * sum(m['win'] for m in ms) / len(ms)) for l, ms in groups if ms])
    for field in ('kills', 'deaths', 'assists', 'score'):
        values = []
        for labels, ms in groups:
            samples = [m[field] for m in ms if m.get(field) is not None]
            if samples:
                values.append((labels, sum(samples) / len(samples)))
        gauge('average_' + field, 'Average ' + field + ' over covered saved matches.', values)
    gauge('scored_games', 'Saved matches with a Rift Score.', [(l, sum(m.get('score') is not None for m in ms)) for l, ms in groups])
    champions = sorted({m['champion'] for m in matches})
    for field in ('games', 'win_rate_percent', 'score'):
        values = []
        for champion in champions:
            ms = [m for m in matches if m['champion'] == champion]
            scores = [m['score'] for m in ms if m.get('score') is not None]
            value = len(ms) if field == 'games' else (100 * sum(m['win'] for m in ms) / len(ms) if field == 'win_rate_percent' else (sum(scores) / len(scores) if scores else None))
            values.append(({'champion': champion}, value))
        gauge('champion_' + field, 'Saved champion ' + field + '.', values)
    latest = max(matches, key=lambda m: m['playedAt'], default=None)
    gauge('latest_match_timestamp_seconds', 'Start time of newest saved match, Unix seconds.', [({}, latest['playedAt'] / 1000)] if latest else [])
    mastery = (profile or {}).get('mastery')
    gauge('mastery_available', 'Whether a saved mastery snapshot is available.', [({}, int(mastery is not None))])
    if mastery is not None:
        for field in ('points', 'level'):
            gauge('mastery_' + field, 'Latest saved champion mastery ' + field + '.',
                  [({'champion': m.get('name') or str(m['championId']), 'champion_id': m['championId']}, m.get(field))
                   for m in mastery])
        gauge('mastery_combined_points', 'Total mastery points in the saved Riot snapshot.',
              [({}, sum(m.get('points', 0) for m in mastery))])
        gauge('mastery_champions', 'Number of champions with positive mastery points.',
              [({}, sum(m.get('points', 0) > 0 for m in mastery))])
    # ID-based series join match summaries to mastery despite display-name differences.
    catalog = {int(c['championId']): c.get('name') for c in (profile or {}).get('champions', [])}
    catalog.update({int(c['championId']): c.get('name') for c in (mastery or []) if c.get('name')})
    detail_values = {field: [] for field in ('games', 'wins', 'losses', 'scored_games',
                                             'kills', 'deaths', 'assists', 'score')}
    champion_ids = sorted({int(m['championId']) for m in matches if m.get('championId') is not None})
    for champion_id in champion_ids:
        champion_matches = [m for m in matches if m.get('championId') is not None and int(m['championId']) == champion_id]
        name = catalog.get(champion_id) or champion_matches[0]['champion']
        for queue_name, ids in QUEUES.items():
            ms = [m for m in champion_matches if m['queue'] in ids]
            labels = {'champion': name, 'champion_id': champion_id, 'queue': queue_name}
            totals = {'games': len(ms), 'wins': sum(bool(m['win']) for m in ms),
                      'losses': sum(not m['win'] for m in ms),
                      'scored_games': sum(m.get('score') is not None for m in ms)}
            for field, value in totals.items():
                detail_values[field].append((labels, value))
            for field in ('kills', 'deaths', 'assists', 'score'):
                samples = [m[field] for m in ms if m.get(field) is not None]
                if samples:
                    detail_values[field].append((labels, sum(samples) / len(samples)))
    for field, values in detail_values.items():
        gauge('champion_detail_' + field, 'Saved champion ' + field + '; filtered by queue. Averages omit missing values.', values)
    # Separate role series preserve existing champion/overview metric contracts.
    roles = ('TOP', 'JUNGLE', 'MIDDLE', 'BOTTOM', 'UTILITY', 'ARAM', 'UNKNOWN')
    def role_of(match):
        if match['queue'] in QUEUES['aram'] + QUEUES['mayhem']:
            return 'ARAM'
        value = str(match.get('role') or '').upper()
        return value if value in roles and value != 'ARAM' else 'UNKNOWN'

    def summaries(prefix, subsets):
        fields = {field: [] for field in ('games', 'wins', 'losses', 'scored_games',
                                          'kills', 'deaths', 'assists', 'score')}
        for labels, ms in subsets:
            for field, value in {'games': len(ms), 'wins': sum(bool(m['win']) for m in ms),
                                 'losses': sum(not m['win'] for m in ms),
                                 'scored_games': sum(m.get('score') is not None for m in ms)}.items():
                fields[field].append((labels, value))
            for field in ('kills', 'deaths', 'assists', 'score'):
                samples = [m[field] for m in ms if m.get(field) is not None]
                if samples:
                    fields[field].append((labels, sum(samples) / len(samples)))
        for field, values in fields.items():
            gauge(prefix + field, 'Saved ' + field + ' by queue and reported role; averages skip missing values.', values)

    role_subsets, champion_role_subsets = [], []
    for queue_labels, queue_matches in groups:
        queue_name = queue_labels['queue']
        for role in ('all', *roles):
            ms = [m for m in queue_matches if role == 'all' or role_of(m) == role]
            role_subsets.append(({'queue': queue_name, 'role': role}, ms))
            for champion_id in champion_ids:
                cms = [m for m in ms if m.get('championId') is not None and int(m['championId']) == champion_id]
                # Unknown/empty combinations remain unavailable, not invented zero samples.
                if not cms:
                    continue
                name = catalog.get(champion_id) or cms[0]['champion']
                champion_role_subsets.append(({'champion': name, 'champion_id': champion_id,
                                              'queue': queue_name, 'role': role}, cms))
    summaries('role_', role_subsets)
    summaries('champion_role_', champion_role_subsets)
    return '\n'.join(lines) + '\n'


@app.get('/metrics')
def metrics():
    load_dotenv(Path(__file__).resolve().parent.parent / '.env', override=True)
    player = os.getenv('RIOT_ID', 'Bagabondu#1909').strip()
    # Avoid storage.connect(): scraping must never create or modify the journal.
    with closing(sqlite3.connect(storage.DB.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        # Older summaries omit the role. Read details only for those matches.
        rows = db.execute("""SELECT m.body, d.body FROM matches m
            LEFT JOIN details d ON d.player=m.player AND d.id=m.id
                AND COALESCE(json_extract(m.body, '$.role'), '') IN ('', 'UNKNOWN')
            WHERE m.player=?""", (player,)).fetchall()
        profile_row = db.execute('SELECT body FROM profiles WHERE player=?', (player,)).fetchone()
    matches = []
    for body, detail_body in rows:
        match = json.loads(body)
        if detail_body:
            detail = json.loads(detail_body)
            participants = detail['raw']['info']['participants']
            match['role'] = next((p.get('teamPosition') for p in participants
                                  if p.get('puuid') == detail['puuid']), None)
        matches.append(match)
    return Response(render_metrics(player, [m for m in matches if eligible_summary(m)],
                                   json.loads(profile_row[0]) if profile_row else None),
                    media_type='text/plain; version=0.0.4')


async def riot_key_rejected(client, key, player):
    name, _, tag = player.rpartition('#')
    if not key or not name or not tag:
        return -1
    url = ('https://europe.api.riotgames.com/riot/account/v1/accounts/by-riot-id/'
           f'{quote(name, safe="")}/{quote(tag, safe="")}')
    try:
        response = await client.get(url, headers={'X-Riot-Token': key})
    except httpx.RequestError:
        return -1
    if response.status_code in (401, 403):
        return 1
    return 0 if response.status_code in (200, 404) else -1


def configured_player():
    load_dotenv(Path(__file__).resolve().parent.parent / '.env', override=True)
    return os.getenv('RIOT_ID', 'Bagabondu#1909').strip()


@app.get('/api-key-metrics')
async def api_key_metrics():
    player = configured_player()
    async with httpx.AsyncClient(timeout=5) as client:
        value = await riot_key_rejected(client, os.getenv('RIOT_API_KEY', '').strip(), player)
    return Response(f'lol_riot_api_key_rejected {value}\n', media_type='text/plain; version=0.0.4')


@app.get('/match-check-metrics')
def match_check_metrics():
    player = configured_player()
    with closing(sqlite3.connect(storage.DB.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        row = db.execute('SELECT body FROM settings WHERE name=?', (f'match_check:{player}',)).fetchone()
    check = json.loads(row[0]) if row else {}
    states = {'queued': 1, 'checking': 2, 'completed': 3, 'retrying': 4,
              'interrupted': 5, 'key_rejected': 6}
    values = {'status': states.get(check.get('status'), 0),
              'timestamp_seconds': check.get('checked_at'),
              'last_success_timestamp_seconds': check.get('successful_at'),
              'matches_saved': check.get('count', 0)}
    return Response(''.join(f'lol_match_check_{key} {float(value)}\n'
                            for key, value in values.items() if value is not None),
                    media_type='text/plain; version=0.0.4')
