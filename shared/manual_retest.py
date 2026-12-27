"""Manual Actions adapter. Estimates are offline. Provision each private ledger once."""
from __future__ import annotations

from argparse import Namespace
from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import uuid

import model_port as mp
import retest

ROOT = Path(__file__).resolve().parent.parent
DB = 'calls.sqlite3'
LOCK = 'dispatch.lock'


class Refused(Exception):
    """Only fixed instructions, never values from a run, may reach Actions logs."""


def require(ok, message):
    if not ok:
        raise Refused(message)


def outside_checkout(raw, env):
    path = Path(raw)
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
            'Use an absolute canonical path without symlinks.')
    for root in (ROOT, env.get('GITHUB_WORKSPACE'), env.get('RUNNER_TEMP')):
        if root:
            require(not path.is_relative_to(Path(root).resolve()),
                    'Keep state and captures outside the checkout and runner temp.')
    return path


def provision(env):
    require(not env.get('GITHUB_ACTIONS'), 'Provision once on the private host outside Actions.')
    state = outside_checkout(env['RETEST_STATE_DIR'], env)
    state.mkdir(mode=0o700, exist_ok=False)
    (state / LOCK).touch(mode=0o600, exist_ok=False)
    ledger_id = uuid.uuid4().hex
    with closing(mp.safe_db(state / DB)) as db:
        db.execute('CREATE TABLE manual_ledger (id TEXT PRIMARY KEY)')
        db.execute('INSERT INTO manual_ledger VALUES (?)', (ledger_id,))
    return {'RETEST_LEDGER_ID': ledger_id}


@contextmanager
def locked_ledger(state, ledger_id):
    # Linux runner only. Never create an empty ledger on a dispatch.
    import fcntl

    cache = state / DB
    for obj, mode in ((state, stat.S_IFDIR | 0o700), (cache, stat.S_IFREG | 0o600),
                      (state / LOCK, stat.S_IFREG | 0o600)):
        st = obj.lstat()
        require(st.st_uid == os.getuid() and st.st_mode == mode
                and (obj == state or st.st_nlink == 1),
                'Check ownership and permissions on the private ledger.')
    # Lock a separate inode so this never interferes with SQLite's own locks.
    with (state / LOCK).open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(sqlite3.connect(cache.as_uri() + '?mode=ro', uri=True)) as db:
            require(db.execute('SELECT id FROM manual_ledger').fetchall() == [(ledger_id,)],
                    'Restore the approved ledger before proceeding.')
            if db.execute("SELECT 1 FROM calls_v1 WHERE state != 'done' LIMIT 1").fetchone():
                raise mp.Pending()
        yield cache


def paid_options(a, env):
    branch = env.get('RETEST_DEFAULT_BRANCH')
    require(branch and env.get('GITHUB_REF') == 'refs/heads/' + branch
            and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and env.get('GITHUB_REF_PROTECTED') == 'true'
            and env.get('GITHUB_RUN_ATTEMPT') == '1'
            and env.get('RUNNER_ENVIRONMENT') == 'self-hosted'
            and env.get('RETEST_PRIVATE') == 'true'
            and env.get('RETEST_LIVE') == 'true' and env.get('RETEST_CONFIRM') == 'APPROVE',
            'Live requires a fresh confirmed dispatch on the protected private default branch.')
    a.max_budget, a.max_call_cost = env['RETEST_BUDGET'], env['RETEST_CALL_CAP']
    a.currency = env['RETEST_CURRENCY']
    calls = env['RETEST_MAX_CALLS']
    require(a.currency in ('USD', 'CNY', 'EUR')
            and re.fullmatch('[1-9][0-9]{0,2}', calls) and int(calls) <= 320
            and 0 < mp.money(a.max_call_cost) <= mp.money(a.max_budget)
            <= mp.money(env['RETEST_TOTAL_CAP']),
            'Choose positive limits within the approved currency and cumulative cap.')
    a.max_calls = int(calls)
    a.expected_model = mp.model_id(env['EXPECTED_MODEL'])
    a.token_field = env.get('RETEST_TOKEN_FIELD') or 'max_completion_tokens'
    require(a.token_field in ('max_completion_tokens', 'max_tokens'),
            'Choose a supported generation limit field.')
    a.proxy = env.get('RETEST_PROXY') or None
    mp.proxy_target(a.proxy)
    auth = env['API_KEY']
    require(mp.target(env['BASE_URL'])[3] in ('official', 'third_party_compatible')
            and len(auth) >= 8 and auth.isascii() and all(32 < ord(c) < 127 for c in auth),
            'Live needs an approved remote HTTPS destination and API credential.')
    return dict(MODEL=mp.model_id(env['MODEL']), BASE_URL=env['BASE_URL'], API_KEY=auth)


def aggregates(a, result):
    # The study scorers produce fixed group names and numeric metrics. Drop free text.
    scores = result['score']
    if a.study == 'public' and a.panel == 'six':
        scores = scores['arms']
    ledger, usage = result['ledger'], result['usage']
    return dict(mode='live', source=result['source'], matched_expected_model=True,
                invocations=result['invocations'], cached_at_start=result['cached_at_start'],
                new_ceiling_micros=result['new_ceiling_micros'],
                used_ceiling_micros=ledger['used_ceiling_micros'],
                remaining_micros=ledger['remaining_micros'],
                input_tokens=usage['input_tokens'], output_tokens=usage['output_tokens'],
                score=scores)


def execute(mode, env):
    if mode == 'init':
        return provision(env)
    require(mode in ('estimate', 'live'), 'Use estimate, live or init.')
    study = env.get('RETEST_STUDY', 'a02')
    size = env.get('RETEST_CASES', '1')
    panel = env.get('RETEST_PANEL', 'six')
    require(panel in ('six','trap','long','relay') and (study=='public' or panel=='six'),
            'Choose a public panel or leave the panel on six for other studies.')
    require(study in ('a02', 'a07', 'a07-schema', 'public')
            and (size == 'full' or re.fullmatch('[1-9][0-9]?', size)), 'Invalid study or case count.')
    capture = outside_checkout(env['RETEST_CAPTURE_DIR'], env) if study == 'public' else None
    a = Namespace(study=study.removesuffix('-schema'), schema=study == 'a07-schema', panel=panel,
                  full=size == 'full', sample=1 if size == 'full' else int(size), capture=capture,
                  api_options='portable', token_field='max_completion_tokens', max_call_cost=None,
                  currency='USD', live=mode == 'live', replay=False, local_free=False,
                  proxy_env=False, http_timeout=60, out=None)
    credentials = {}
    if a.live:
        credentials = paid_options(a, env)
        state = outside_checkout(env['RETEST_STATE_DIR'], env)
        ledger_id = env['RETEST_LEDGER_ID']
        require(re.fullmatch('[0-9a-f]{32}', ledger_id), 'Configure the approved ledger ID.')

    with retest.isolated_tools():
        summary, jobs, score = retest.plan(a, credentials.get('MODEL', 'preview'))
        if not a.live:
            # An estimate has no approved price, service credentials or ledger.
            summary.pop('currency')
            return dict(summary, mode='estimate', invocations=0, network=False)
        with locked_ledger(state, ledger_id) as a.cache:
            os.environ.update(credentials)
            result = retest.run(a, jobs, score)
            return dict(summary, **aggregates(a, result))


def main(args):
    try:
        require(len(args) <= 1, 'Use estimate, live or init.')
        # Do not forward diagnostic text, paths, provider errors, IDs or raw rows.
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            data = mp.pack(execute(args[0] if args else 'estimate', os.environ))
    except Refused as exc:
        return str(exc)
    except mp.Pending:
        return 'Unresolved reservation. Reconcile privately before any further calls.'
    except (mp.BudgetStop, mp.ConfigError):
        return 'Stopped. Check approved limits, cache, model identity and configuration privately.'
    except (Exception, SystemExit):
        return 'Stopped. Check the trusted checkout, tools, capture and original ledger privately.'
    print(data)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
