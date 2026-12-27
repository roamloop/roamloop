"""Offline estimates and opt-in, budgeted retests of fixed synthetic or public cases."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import experiments
import model_port as mp
from model_port import check, key, pack

ROOT = Path(__file__).resolve().parent.parent


@contextmanager
def isolated_tools():
    """Local scorers and their subprocesses need neither credentials nor service URLs."""
    env = os.environ.copy()
    try:
        os.environ.clear()
        os.environ.update({k: env[k] for k in ('PATH', 'LANG', 'LC_ALL', 'SystemRoot',
                                              'COMSPEC', 'PATHEXT') if k in env})
        os.environ['NODE_DISABLE_COMPILE_CACHE'] = '1'
        yield
    finally:
        os.environ.clear()
        os.environ.update(env)


def a02(model):
    path = ROOT / 'projects/A02'
    sys.path.insert(0, str(path))
    import api

    m = api.m
    m.verify()
    qs = m.tasks(path / 'tasks.json')
    skills = {'bare': '', 'full': m.read(path / 'SKILL.md', 64000),
              'short': m.read(path / 'short.md', 64000)}
    jobs = api.build(qs, skills, model)

    def score(selected, rows):
        trials, _ = m.validate(api.convert(rows, 'new', selected), qs)
        ids = {r['task_id'] for r in trials}
        out = {}
        for split in ('main', 'holdout'):
            group = m.matrix(trials, {i: qs[i] for i in qs if i in ids}, split)
            if group['n']:
                cells = group['cells']
                out[split] = dict(tasks=group['n'], arms={
                    arm: {k: cells['new_' + arm][k] for k in ('attempts', 'passed')}
                    for arm in skills}, full_minus_bare=group['gains']['new']['value'])
        return out

    return jobs, 'task_id', list(qs), score


def a07(schema):
    sys.path.insert(0, str(ROOT / 'projects/A07'))
    import diagnose as d
    import full_schema
    import report

    cases = d.verify()
    jobs = (full_schema.prepare() if schema else d.prepare(cases))[2]

    def score(selected, rows):
        pairs = d.paired(cases, selected, rows)
        metrics = report.metrics(dict(cases=cases, sources=[dict(id='run', rows=pairs)]))
        out = {}
        for label, group in metrics.items():
            if '/combined/' in label:
                continue
            out[label.removeprefix('run/')] = {
                **{k: group[k] for k in ('tasks', 'pairs', 'saved', 'lost')},
                **{arm: {k: group[arm][k] for k in ('choose', 'deliver')}
                   for arm in ('before', 'after')}}
        return out

    return jobs, 'id', [c['id'] for c in cases], score


def public(capture):
    path = ROOT / 'studies/definitions'
    check((path / 'frontier.py').is_file(), 'Public study module unavailable.')
    sys.path.insert(0, str(path))
    import frontier

    # Only the trusted module is imported. The capture directory is data.
    jobs = frontier.jobs(capture)
    ids = list(dict.fromkeys(j['meta']['case'] for j in jobs))
    return jobs, 'case', ids, lambda selected, rows: frontier.score(rows)


def plan(a, model):
    check(not a.schema or a.study == 'a07', '--schema requires a07.')
    check((a.study == 'public') == bool(a.capture), 'Use --capture DIR with public only.')
    check(a.study == 'public' or a.panel == 'six', '--panel requires public.')
    if a.study == 'a02':
        jobs, field, ids, score = a02(model)
    elif a.study == 'a07':
        jobs, field, ids, score = a07(a.schema)
    elif a.panel == 'six':
        jobs, field, ids, score = public(a.capture)
    else:
        path = ROOT / 'studies/definitions'
        sys.path.insert(0, str(path))
        import confirmation
        jobs = confirmation.panel(a.capture, a.panel)
        field, score = 'case', confirmation.score
        ids = list(dict.fromkeys(j['meta'][field] for j in jobs))
    n = len(ids) if a.full else a.sample
    check(1 <= n <= len(ids), 'Choose fewer cases or use --full.')
    chosen = set(ids[:n])
    selected = [j for j in jobs if j['meta'][field] in chosen]
    check({j['meta'][field] for j in selected} == chosen, 'Incomplete case list.')
    ceiling = mp.money(a.max_call_cost) if a.max_call_cost is not None else None
    summary = dict(study=a.study, scope='full' if n == len(ids) else 'sample',
                   cases=n, full_cases=len(ids), planned=len(selected), full_planned=len(jobs),
                   api_options=a.api_options, token_field=a.token_field,
                   max_messages_bytes=max(len(pack(j['messages']).encode()) for j in selected),
                   max_decode_per_call=max(j['limit'] for j in selected),
                   decode_ceiling=sum(j['limit'] for j in selected), currency=a.currency,
                   gross_ceiling_micros=None if ceiling is None else ceiling * len(selected))
    if a.study == 'public':
        summary['panel'] = a.panel
    if a.study == 'a07':
        summary['presentation'] = 'schema' if a.schema else 'compact'
    return summary, selected, score


def identify(row, port, expected):
    check(row['source'] == port.dst[3] and row['endpoint_ref'] == key(port.dst)[:16]
          and row['model_requested'] == port.model, 'Source, endpoint or request ID changed.')
    returned = row.get('model_returned')
    reported = (row.get('model_body'), row.get('model_header'), *row.get('model_headers', []))
    check(row.get('identity_status') == 'reported' and returned
          and {r for r in reported if r} == {returned},
          'Missing or conflicting model ID. No score.')
    check(expected in (None, returned), 'Returned model ID changed. No score.')
    return mp.model_id(returned)


def cached_rows(port, jobs, a):
    """Use the same trial labels, parameters and legacy cache matching as experiments.record."""
    hits = {}
    expected = mp.model_id(a.expected_model) if a.expected_model is not None else None
    for j in jobs:
        params = dict(seed=j['seed'], temperature=.7, top_p=.8) if a.api_options == 'seeded' else {}
        try:
            row = port.chat(j['messages'], trial=j['label'], max_tokens=j['limit'], params=params)
        except mp.Offline:
            continue
        expected = identify(row, port, expected)
        hits[j['label']] = {**row, 'settings': {**params, 'limit': j['limit']},
                            'meta': j['meta'], 'job_hash': key(j)}
    return hits, expected


def check_journal(path, hits):
    """Do not silently reuse an existing journal with a replaced or inconsistent ledger."""
    check(not path.is_symlink(), 'Choose a private journal.')
    if not path.exists():
        return
    st = path.stat()
    check(path.is_file() and st.st_nlink == 1 and (os.name != 'posix' or
          (st.st_uid == os.getuid() and st.st_mode & 0o077 == 0)), 'Use a private 600 journal.')
    with path.open(encoding='utf8') as f:
        for line in f:
            row = json.loads(line, object_pairs_hook=mp.unique_fields)
            hit = hits.get(row['label'])
            check(hit and all(row[k] == v for k, v in hit.items()
                              if k not in ('cache_hit', 'new_reservation_micros')),
                  'Journal and cache disagree. Restore the original cache and settings.')


def usage(rows):
    """Describe the scored responses, including cache hits, separately from new reservations."""
    totals = {}
    for name in ('input_tokens', 'output_tokens', 'cached_tokens', 'cache_write_tokens', 'reasoning_tokens', 'fee_micros'):
        values = [r.get(name) for r in rows if type(r.get(name)) is int]
        totals[name] = sum(values) if len(values) == len(rows) else None
        totals[name + '_rows'] = len(values)
    return dict(rows=len(rows), status=dict(Counter(r['status'] for r in rows)),
                fee_basis=dict(Counter(r['fee_basis'] for r in rows)), **totals)


def run(a, jobs, score):
    # A dry port checks the whole batch, including pending or already paid requests.
    # Port.chat on the live path still reserves each new request in its own transaction.
    port = mp.from_args(argparse.Namespace(**{**vars(a), 'live': False}))
    check(not a.replay or a.cache.expanduser().is_file(), 'Replay requires an existing cache.')
    hits, expected = cached_rows(port, jobs, a)
    missing = len(jobs) - len(hits)
    check(not a.replay or not missing, 'Incomplete cache. Replay sent no requests.')
    check(a.max_calls is None or missing <= a.max_calls, 'Cache misses exceed --max-calls.')
    if missing and not port.local_free:
        check(port.ceiling > 0, 'Paid calls need a positive --max-call-cost.')
        check(missing * port.ceiling <= port.balance()['remaining_micros'],
              'Insufficient cumulative --max-budget for this batch. Nothing sent.')
    ref = key([port.dst, port.model, a.api_options, a.token_field, jobs])[:20]
    out = a.out or a.cache.expanduser().with_name(f'{a.study}-{ref}.private.jsonl')
    check_journal(out, hits)
    options = argparse.Namespace(**{**vars(a), 'out': out, 'local_weights': None,
                                    'live': a.live and missing > 0,
                                    'max_calls': 1 if missing else len(jobs)})
    # Stop at the first identity change, even partway through a paid batch. Keep
    # the frozen writer's native manifest, fsync, permissions and restart checks.
    completed = 0
    while completed < len(jobs):
        with redirect_stdout(io.StringIO()):
            rows = experiments.record(jobs, options)
        check(len(rows) > completed, 'Journal did not advance.')
        for row in rows[completed:]:
            expected = identify(row, port, expected)
        completed = len(rows)
        if sys.stderr.isatty() and missing and (completed % 20 == 1 or completed == len(jobs)):
            print('Completed', completed, '/', len(jobs), file=sys.stderr, flush=True)
    sent = sum(row['label'] not in hits and not row['cache_hit'] for row in rows)
    with isolated_tools():
        result = score(jobs, rows)
    return dict(mode='replay' if a.replay else 'live', source=port.dst[3],
                network=bool(sent), invocations=sent,
                endpoint_ref=key(port.dst)[:16], model_requested=port.model,
                model_returned=expected, manifest=rows[0]['manifest'],
                cached_at_start=len(hits), new_ceiling_micros=missing * port.ceiling,
                ledger=port.balance(), usage=usage(rows), score=result)


def cli():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('study', choices=('a02', 'a07', 'public'))
    p.add_argument('--panel', choices=('six','trap','long','relay'), default='six',
                   help='Public tools. Six choices, three choices, catalog subset or single-message control.')
    p.add_argument('--capture', type=Path, help='Verified public definitions directory.')
    p.add_argument('--schema', action='store_true', help='A07 full parameter table, separate run.')
    scope = p.add_mutually_exclusive_group()
    scope.add_argument('--sample', type=int, default=1, metavar='N', help='First N complete cases (default 1).')
    scope.add_argument('--full', action='store_true', help='All cases in this study.')
    p.add_argument('--estimate', action='store_true', help='Explicit offline estimate. Incompatible with --live and --replay.')
    p.add_argument('--replay', action='store_true', help='Score a complete local cache offline.')
    p.add_argument('--expected-model', help='Require this exact returned model ID.')
    p.add_argument('--max-calls', type=int, help='Optional guard on all cache misses in this batch.')
    p.add_argument('--out', type=Path, help='Private JSONL journal, default beside the cache.')
    p.add_argument('--api-options', choices=('portable', 'seeded'), default='portable')
    mp.flags(p)
    p.set_defaults(max_budget=None)
    a = p.parse_args()
    check(not (a.replay and a.live), 'Choose --live or --replay.')
    check(not a.estimate or not (a.live or a.replay), 'An estimate cannot send requests or replay a ledger.')
    check(a.max_calls is None or a.max_calls >= 0, '--max-calls must be nonnegative.')
    check(not a.live or a.max_budget is not None, 'Set an explicit --max-budget with --live.')
    a.max_budget = a.max_budget if a.max_budget is not None else '0'
    mp.money(a.max_budget)
    active = a.live or a.replay
    if active:
        check(os.getenv('BASE_URL') and os.getenv('MODEL'), 'Set BASE_URL and MODEL explicitly.')
    model = mp.model_id(os.environ['MODEL']) if active else 'preview'
    with isolated_tools():
        summary, jobs, score = plan(a, model)
    if active:
        summary.update(run(a, jobs, score))
    else:
        summary.update(mode='estimate', network=False, invocations=0)
    print(pack(summary))


if __name__ == '__main__':
    try:
        cli()
    except (mp.ConfigError, mp.Pending, mp.BudgetStop, mp.Offline) as exc:
        sys.exit(str(exc))
    except (OSError, sqlite3.Error, subprocess.SubprocessError):
        sys.exit('Check private files, locks and local dependencies. A07 needs Node.js and pdftotext.')
    except (ValueError, TypeError, KeyError, ImportError, RuntimeError, AssertionError):
        sys.exit('Invalid study inputs, capture, journal or score. See RETEST.md.')
