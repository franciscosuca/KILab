"""Read usage metadata from this Mac. Never export prompt text or credentials."""

import json
import os
import re
import socket
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

HOME = Path(os.environ.get('HERMES_HOME', '~/.hermes')).expanduser()
OMLX_LOGS = Path(os.environ.get('OMLX_LOG_DIR', '~/.omlx/logs')).expanduser()
FIELDS = ('input', 'output', 'cached', 'writes')
LOCAL = {'omlx', 'lmstudio', 'ollama', 'llamacpp', 'llama.cpp', 'hermes-local', 'unsloth'}
CLOUD = {'anthropic', 'openai', 'openrouter', 'nous', 'codex', 'openai-codex', 'copilot',
         'copilot-acp', 'google', 'gemini', 'deepseek', 'xai', 'mistral', 'groq', 'together',
         'fireworks', 'bedrock', 'azure', 'minimax', 'kimi', 'moonshot', 'cerebras'}
STAMP = r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+)'
OMLX_LINE = re.compile(STAMP + r'.*Chat completion: model=(.+?), ([\d,]+) tokens in .*?prompt: ([\d,]+)')
CALL_LINE = re.compile(STAMP + r'.*?\[([^\]]+)\].*?API call #(\d+): model=(\S+) provider=moa in=(\d+) out=(\d+).*?latency=[\d.]+s(.*)')
SCHEMA = ('session_id, model, billing_provider, billing_base_url, task, api_call_count, '
          'input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, '
          'actual_cost_usd, estimated_cost_usd, first_seen, last_seen')


def count(value):
    return int(value or 0)


def stamp(value):
    return datetime.strptime(value, '%Y-%m-%d %H:%M:%S,%f').timestamp()


def text_time(value):
    return datetime.fromtimestamp(value).astimezone().isoformat(timespec='seconds')


def day(value):
    return text_time(value)[:10]


def route(provider, base_url=''):
    provider = (provider or '').lower()
    try:
        target = urlsplit(base_url or '')
        if target.hostname in {'127.0.0.1', 'localhost', '::1', 'host.docker.internal'}:
            mapping = {8000: 'omlx', 1234: 'lmstudio', 11434: 'ollama',
                       18434: 'hermes-local', 18435: 'hermes-local'}
            if provider in {'custom', 'unknown', ''} and target.port in mapping:
                provider = mapping[target.port]
        if provider in {'custom', 'unknown', ''} and target.hostname == 'openrouter.ai':
            provider = 'openrouter'
    except ValueError:
        pass
    return (provider or 'unknown', 'local' if provider in LOCAL else
            'cloud' if provider in CLOUD else 'unknown')


def item(model, provider, source, first, last, tokens, calls=1, actual=None,
         estimated=None, profile=None, base_url=''):
    provider, execution = route(provider, base_url)
    return {'model': model or '(unreported)', 'provider': provider, 'source': source,
            'execution': execution, 'profile': profile, 'first_day': day(first),
            'last_day': day(last), 'calls': calls, 'actual': actual, 'estimated': estimated,
            **dict(zip(FIELDS, tokens))}


def totals(rows):
    return {k: (None if any(r[k] is None for r in rows) else sum(r[k] for r in rows))
            for k in FIELDS}


def trace_tokens(usage):
    return tuple(count(usage.get(f'{field}_tokens')) for field in
                 ('input', 'output', 'cache_read', 'cache_write'))


def read_omlx(notes):
    groups = defaultdict(lambda: [0, 0, 0])
    seen = set()
    files = sorted(OMLX_LOGS.glob('server.log*'))
    for file in files:
        if not file.is_file() or file.suffix == '.gz':
            continue
        try:
            with file.open(encoding='utf-8', errors='replace') as lines:
                for line in lines:
                    if 'Chat completion:' not in line or not (m := OMLX_LINE.match(line)):
                        continue
                    event = m.groups()
                    if event in seen:
                        continue
                    seen.add(event)
                    ts, model, out, inp = event
                    row = groups[(ts[:10], model)]
                    row[0] += int(inp.replace(',', ''))
                    row[1] += int(out.replace(',', ''))
                    row[2] += 1
        except OSError:
            notes.append(f'Could not read oMLX log: {file.name}.')
    if not groups:
        notes.append('No readable oMLX chat-completion records. Hermes oMLX totals may still appear.')
    result = []
    for (date, model), (inp, out, calls) in groups.items():
        at = datetime.fromisoformat(date).timestamp()
        result.append(item(model, 'omlx', 'oMLX logs', at, at, (inp, out, None, None), calls))
    return result, set(groups)


def read_traces(root, notes):
    grouped = defaultdict(list)
    broken = 0
    for file in sorted((root / 'moa-traces').glob('*.jsonl')):
        try:
            with file.open(encoding='utf-8') as lines:
                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        raw = json.loads(line)
                        grouped[raw['session_id']].append({
                            'ts': float(raw['ts']), 'preset': raw.get('preset') or '(unknown preset)',
                            'references': [{k: ref.get(k) for k in ('model', 'provider', 'usage',
                                                                     'cost_usd', 'cost_status')}
                                           for ref in raw.get('references', [])],
                            'aggregator': {k: raw['aggregator'].get(k) for k in ('model', 'provider')},
                        })
                    except (KeyError, ValueError, TypeError, AttributeError):
                        broken += 1
        except (OSError, UnicodeError):
            broken += 1
    if broken:
        notes.append(f'{root.name}: {broken} MoA trace records or files could not be read.')
    return grouped


def read_moa_calls(root, sessions, notes):
    found = defaultdict(list)
    seen = set()
    if not sessions:
        return found
    for file in sorted((root / 'logs').glob('agent.log*')):
        if not file.is_file() or file.suffix == '.gz':
            continue
        try:
            with file.open(encoding='utf-8', errors='replace') as lines:
                for line in lines:
                    if 'provider=moa in=' not in line or not (m := CALL_LINE.match(line)):
                        continue
                    ts, sid, seq, preset, inp, out, extra = m.groups()
                    event = (ts, sid, seq, preset, inp, out, extra)
                    if sid not in sessions or event in seen:
                        continue
                    seen.add(event)
                    cache = re.search(r'\bcache=(\d+)/', extra)
                    write = re.search(r'\bwrite=(\d+)', extra)
                    cache, write = (int(cache[1]) if cache else 0, int(write[1]) if write else 0)
                    if int(inp) >= cache + write:
                        found[sid].append((stamp(ts), int(seq), preset,
                                           (int(inp) - cache - write, int(out), cache, write)))
        except OSError:
            notes.append(f'{root.name}: could not read {file.name}.')
    return found


def prompt_numbers(db, sid):
    return [float(t) for t, in db.execute(
        "SELECT timestamp FROM messages WHERE session_id = ? AND role = 'user' "
        'AND timestamp IS NOT NULL ORDER BY timestamp, id', (sid,))]


def split_moa(db, root, profile, notes):
    traces = read_traces(root, notes)
    calls = read_moa_calls(root, traces, notes)
    groups = []
    portions = defaultdict(list)
    for sid, series in traces.items():
        boundaries = prompt_numbers(db, sid)
        series.sort(key=lambda rec: rec['ts'])
        ordered = sorted(calls.get(sid, []))
        used = set()
        for index, trace in enumerate(series):
            ts, preset = trace['ts'], trace['preset']
            number = sum(t <= ts for t in boundaries)
            next_prompt = boundaries[number] if number < len(boundaries) else float('inf')
            next_trace = series[index + 1]['ts'] if index + 1 < len(series) else float('inf')
            end = min(next_prompt, next_trace)
            match = [idx for idx, call in enumerate(ordered)
                     if idx not in used and abs(call[0] - ts) <= 1.0
                     and call[2].removeprefix('moa:') == preset]
            references, unreported = [], 0
            for ref in trace['references']:
                u = ref.get('usage')
                if not isinstance(u, dict) or not u:
                    unreported += 1
                    continue
                cost = ref.get('cost_usd')
                actual = cost if ref.get('cost_status') == 'actual' else None
                estimated = cost if ref.get('cost_status') == 'estimated' else None
                references.append(item(ref['model'], ref['provider'], 'MoA reference', ts, ts,
                                       trace_tokens(u), actual=actual, estimated=estimated, profile=profile))
            agg = trace['aggregator']
            bucket = {'profile': profile, 'session': sid, 'time': text_time(ts), 'preset': preset,
                      'prompt': number or None, 'rows': references.copy(), 'matched': False,
                      'unreported': unreported, 'aggregator': agg, 'issue': ''}
            groups.append(bucket)
            if len(match) != 1 or not agg.get('model') or not agg.get('provider') or unreported:
                bucket['issue'] = 'Missing or ambiguous usage. No aggregator tokens assigned.'
                continue
            start = match[0]
            selected = [ordered[start]]
            used.add(start)
            # A new user prompt, trace, preset, or restarted call counter ends the match.
            for pos in range(start + 1, len(ordered)):
                candidate = ordered[pos]
                if (pos in used or candidate[0] >= end or candidate[2] != ordered[start][2]
                        or candidate[1] <= selected[-1][1]):
                    break
                selected.append(candidate)
                used.add(pos)
            observed = tuple(sum(call[3][i] for call in selected) for i in range(4))
            folded = totals(references)
            other = tuple(observed[i] - folded[key] for i, key in enumerate(FIELDS))
            if min(other) < 0:
                bucket['issue'] = 'The log totals do not support this split.'
                continue
            bucket['matched'] = True
            bucket['rows'].append(item(agg['model'], agg['provider'], 'MoA aggregator', ts,
                                       selected[-1][0], other, calls=len(selected), profile=profile))
            portions[(sid, preset)].append((observed, len(selected), bucket['rows']))
    return groups, portions


def read_hermes(omlx_days, notes):
    rows, mixtures, profiles = [], [], []
    default_root = Path.home() / '.hermes'
    roots = [default_root, HOME]
    for base in {default_root, HOME}:
        roots.extend(sorted(p for p in (base / 'profiles').glob('*') if not p.name.startswith('.')))
    used_paths = set()
    for root in roots:
        path = (root / 'state.db').resolve()
        if not path.is_file() or path in used_paths:
            continue
        used_paths.add(path)
        profile = 'default' if root.name == '.hermes' else root.name
        try:
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=3)) as db:
                db.row_factory = sqlite3.Row
                data = list(db.execute(f'SELECT {SCHEMA} FROM session_model_usage'))
                groups, portions = split_moa(db, root, profile, notes)
        except (OSError, sqlite3.Error):
            notes.append(f'{profile}: could not read Hermes usage or the schema is not supported.')
            continue
        profiles.append(profile)
        mixtures.extend(groups)
        main_counts = defaultdict(int)
        for r in data:
            if r['billing_provider'] == 'moa' and not r['task']:
                main_counts[(r['session_id'], r['model'].removeprefix('moa:'))] += 1
        for r in data:
            first, last = r['first_seen'], r['last_seen']
            if first is None or last is None:
                continue
            provider, _ = route(r['billing_provider'], r['billing_base_url'])
            model = r['model'] or '(unreported)'
            tok, calls = trace_tokens(dict(r)), count(r['api_call_count'])
            actual, estimated = r['actual_cost_usd'], r['estimated_cost_usd']
            source = 'Hermes usage'
            if provider == 'moa':
                source = 'MoA unsplit'
                key = (r['session_id'], model.removeprefix('moa:'))
                matched = portions.get(key, []) if not r['task'] and main_counts[key] == 1 else []
                claimed = tuple(sum(part[0][i] for part in matched) for i in range(4))
                claimed_calls = sum(part[1] for part in matched)
                if matched and claimed_calls <= calls and all(a <= b for a, b in zip(claimed, tok)):
                    for _, _, attributed in matched:
                        rows.extend(x for x in attributed if x['provider'] != 'omlx'
                                    or not overlaps_omlx(omlx_days, x['model'], x['first_day'], x['last_day']))
                    tok = tuple(b - a for a, b in zip(claimed, tok))
                    calls -= claimed_calls
                    # The source cost is for the whole MoA row; do not assign it to residual tokens.
                    actual = estimated = None
            if provider == 'omlx' and overlaps_omlx(omlx_days, model, day(first), day(last)):
                continue
            if any(tok) or calls or actual or estimated:
                rows.append(item(model, provider, source, first, last, tok, calls, actual, estimated, profile))
    if not profiles:
        notes.append('No supported Hermes profile database found.')
    return rows, sorted(mixtures, key=lambda m: m['time'], reverse=True), profiles


def overlaps_omlx(days, model, first, last):
    return any(model == name and first <= date <= last for date, name in days)


def openrouter_usage():
    """Optional key-wide billing check. Reads only the environment variable."""
    key = os.environ.get('OPENROUTER_API_KEY')
    if not key or not key.startswith('sk-or-'):
        return {'status': 'No usable OpenRouter key in OPENROUTER_API_KEY.'}
    request = Request('https://openrouter.ai/api/v1/key')
    request.add_unredirected_header('Authorization', f'Bearer {key}')
    try:
        with urlopen(request, timeout=8) as response:
            data = json.load(response)['data']
        return {'status': 'ok', 'today': data.get('usage_daily'), 'month': data.get('usage_monthly'),
                'lifetime': data.get('usage')}
    except HTTPError as error:
        return {'status': f'OpenRouter returned HTTP {error.code}.'}
    except (URLError, TimeoutError, ValueError, TypeError, KeyError):
        return {'status': 'Could not read OpenRouter usage.'}

def snapshot(with_openrouter=False):
    notes = []
    local, days = read_omlx(notes)
    hermes, mixtures, profiles = read_hermes(days, notes)
    return {'machine': socket.gethostname(), 'generated': datetime.now().astimezone().isoformat(timespec='seconds'),
            'profiles': profiles, 'rows': local + hermes, 'mixtures': mixtures, 'notes': notes,
            'openrouter': openrouter_usage() if with_openrouter else None}
