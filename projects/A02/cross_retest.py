"""Re-score the public A02 compatible-service observations offline."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import math
import random
from collections import Counter
import re
from pathlib import Path
import sys

# Isolated Python omits the script directory from the module search path.
if sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import api
import main as m

PAIRS = {
    'gpt': ('gpt-4.1', 'gpt-5.4'),
    'sonnet': ('claude-sonnet-4-6', 'claude-sonnet-5-6'),
}
EXPANDED = {
    'gpt': (*PAIRS['gpt'], 'gpt-6.3-astra'),
    'sonnet': (*PAIRS['sonnet'], 'claude-opus-5-6'),
}
THIRD_IDS = {
    'gpt-6.3-astra': 'gpt-6.3-astra-2026-12-11',
    'claude-opus-5-6': 'claude-opus-5-6',
}
ORIGINAL_SHA = '26760aaf58f2b918aaf01e388ba8ae022090f6d66cef02a7e886bc833c720903'
ORIGINAL_SUMMARY = '1183e8533473ff230e65e139d06559840b5160ec354062a5dd7316f91bd3013c'
SOURCE = 'third_party_compatible'
DATE = '2026-12-26'
DATA = m.BASE / 'cross.jsonl'
ARM = ('bare', 'full', 'short')
FIELDS = set('model_requested model_returned source task_id arm trial status response '
             'input_tokens output_tokens cached_tokens job_hash'.split())
VERSIONS = ('old', 'new')
POINTS = (*VERSIONS, 'third')
USAGE = ('input_tokens', 'output_tokens', 'cached_tokens')
CONFIG = {'api_options': 'portable', 'token_field': 'max_tokens', 'limit': 128, 'seed_sent': False}


def jobs(qs, expanded=False):
    """Rebuild exactly the jobs used by shared/retest.py a02 --full."""
    m.verify()
    skills = {'bare': '', 'full': m.read(m.BASE/'SKILL.md', 64000),
              'short': m.read(m.BASE/'short.md', 64000)}
    return {model: api.build(qs, skills, model)
            for models in (EXPANDED if expanded else PAIRS).values() for model in models}


def validate(records, qs, expanded=False):
    """Resolve a public row to a frozen prompt and require each slot exactly once."""
    series = EXPANDED if expanded else PAIRS
    index = {api.model_port.key(j): j for batch in jobs(qs, expanded).values() for j in batch}
    m.fail(len(index) == (972 if expanded else 648), 'Unexpected task plan')
    where = {model: (pair, ver) for pair, models in series.items()
             for ver, model in zip(POINTS, models)}
    groups = {family: [] for family in series}
    identities = {}
    missing = []
    for row in records:
        m.fail(set(row) == FIELDS and row['source'] == SOURCE, 'Unexpected fields or source')
        digest = row['job_hash']
        m.fail(isinstance(digest, str) and digest in index, 'Duplicate or unknown job')
        job = index.pop(digest)
        meta = job['meta']
        model = row['model_requested']
        m.fail(meta['snapshot'] == model, 'Different requested model')
        m.fail(job['limit'] == CONFIG['limit'] and row['arm'] == meta['arm'] and
               row['task_id'] == meta['task_id'] and type(row['trial']) is int and
               row['trial'] == 1 + m.DEFAULT_SEEDS.index(job['seed']), 'Mismatched trial')
        for field in USAGE:
            n = row[field]
            m.fail(n is None or type(n) is int and 0 <= n < 10**12, 'Invalid usage')
        if row['status'] == 'unreturned':
            m.fail(all(row[k] is None for k in ('response', 'model_returned', *USAGE)),
                   'A missing slot cannot have a reply, returned ID or usage')
            missing.append(row)
            continue
        actual = api.model_port.model_id(row['model_returned'])
        m.fail(identities.setdefault(model, actual) == actual, 'Model identity changed')
        m.fail(THIRD_IDS.get(model, actual) == actual, 'Unexpected reference identity')
        family, version = where[model]
        # Internal seed labels identify repeat slots. No seed was sent to the service.
        # The public endpoint_ref is a batch alias, never a private route identifier.
        groups[family].append({
            **meta, **row, 'run_id': digest, 'version': version, 'snapshot': actual,
            'settings': CONFIG, 'endpoint_ref': 'A02-' + DATE, 'engine': 'chat-completions',
        })
    m.fail(not index and len(set(identities.values())) == len(where), 'Incomplete or ambiguous model set')
    return groups, missing


def tally(rows, key):
    return sum(r[key] for r in rows) if all(r[key] is not None for r in rows) else None


def cell(rows):
    """Use only returned attempts. Preserve null usage when coverage is incomplete."""
    return {
        'attempts': len(rows), 'passed': sum(r['passed'] for r in rows),
        'fence_only_extra': sum(r['fence_only'] for r in rows),
        'errors': dict(Counter(r['reason'] for r in rows if not r['passed'])),
        **{k: tally(rows, k) if rows else None for k in USAGE},
        'cached_tokens_rows': sum(r['cached_tokens'] is not None for r in rows),
    }


def paired(records, task_id, trials, versions):
    lookup = {(r['version'], r['arm'], r['trial']): int(r['passed'])
              for r in records if r['task_id'] == task_id}
    n = len(trials)
    m.fail(len(lookup) == len(versions) * len(ARM) * n and n, 'Unbalanced comparison')
    task = {'id': task_id, 'trials': trials}
    for v in versions:
        counts = {arm: sum(lookup[v, arm, i] for i in trials) for arm in ARM}
        differences = [lookup[v, 'full', i] - lookup[v, 'bare', i] for i in trials]
        task[v] = dict(counts, rescued=differences.count(1), lost=differences.count(-1),
                       gain=sum(differences) / n)
    task['delta'] = task['new']['gain'] - task['old']['gain']
    return task


FENCE = re.compile(r'```(?:json)?[ \t]*\r?\n(.*?)\r?\n```', re.I | re.S)


def fenced_json_only(row, answer):
    """Post-hoc diagnostic only. Never change the recorded response or strict grade."""
    if row['status'] != 'ok' or row['reason'] != 'format':
        return False
    found = FENCE.fullmatch(row['response'].strip())
    return bool(found and '```' not in found[1] and m.grade(found[1], answer) == 'pass')


def task_interval(values):
    """Same paired percentile estimator as main.ci with stable summation on 3.11+."""
    n = len(values)
    m.fail(n >= 2, 'Need two tasks for a resampled interval')
    rng = random.Random(1226)
    draws = sorted(math.fsum(rng.choices(values, k=n))/n for _ in range(10000))
    return dict(value=math.fsum(values)/n, interval=[draws[250], draws[9749]], tasks=n)


def score(group, qs, omitted, family, expanded=False):
    # main.matrix requires exactly three pairs for every task. Preserve its
    # task-weighted estimator and bootstrap while allowing fewer common runs.
    versions = POINTS if expanded else VERSIONS
    checked, duplicates = m.validate([r for r in group if r['version'] in VERSIONS], qs)
    m.fail(not duplicates, 'Duplicate attempt')
    if expanded:
        # Frozen validation supports a maximum of two slots. Validate the
        # extra model by itself and restore its distinct slot before grouping.
        third, duplicates = m.validate([{**r, 'version': 'new'} for r in group
                                        if r['version'] == 'third'], qs)
        m.fail(not duplicates, 'Duplicate reference attempt')
        checked.extend({**r, 'version': 'third'} for r in third)
    for r in checked:
        r['fence_only'] = fenced_json_only(r, qs[r['task_id']]['answer'])
    included = [r for r in checked if (r['task_id'], r['trial']) not in omitted]
    excluded = [r for r in checked if (r['task_id'], r['trial']) in omitted]
    result = {'records': included, 'excluded': excluded}
    for split in ('main', 'holdout'):
        ids = [q for q in qs if qs[q].get('split', 'main') == split]
        common = {q: [i for i in (1, 2, 3) if (q, i) not in omitted] for q in ids}
        tasks = [paired(included, q, trials, versions) for q, trials in common.items() if trials]
        m.fail(len(tasks) >= 2, 'Need two or more tasks with common runs per split')
        blocks = sum(len(task['trials']) for task in tasks)
        cells, raw = {}, {}
        for v in versions:
            for arm in ARM:
                key = v + '_' + arm
                observed = [r for r in checked if r['task_id'] in ids
                            and r['arm'] == arm and r['version'] == v]
                selected = [r for r in observed if (r['task_id'], r['trial']) not in omitted]
                m.fail(len(selected) == blocks, 'Unbalanced arm')
                cells[key] = cell(selected)
                raw[key] = dict(cell(observed), unreturned=3 * len(ids) - len(observed),
                                excluded=len(observed) - len(selected))
        report = dict(n=len(tasks), planned_blocks=len(ids)*3, common_blocks=blocks,
                      cells=cells, raw=raw, paired=tasks,
                      gains={v: task_interval([task[v]['gain'] for task in tasks]) for v in versions},
                      delta=task_interval([task['delta'] for task in tasks]))
        report['flips'] = {
            v: {k: sum(task[v][k] for task in tasks) for k in ('rescued', 'lost')}
            for v in versions
        }
        # Keep equal-run changes visible for readers subtracting bar totals.
        report['per_run_gain'] = {
            v: (cells[v+'_full']['passed'] - cells[v+'_bare']['passed']) / blocks
            for v in versions
        }
        report['majority'] = {
            v: {
                'full_only': [t['id'] for t in tasks if t[v]['full'] > len(t['trials'])/2 >= t[v]['bare']],
                'bare_only': [t['id'] for t in tasks if t[v]['bare'] > len(t['trials'])/2 >= t[v]['full']],
            }
            for v in versions
        }
        if expanded:
            report['third_role'] = 'cross_series_reference' if family == 'sonnet' else 'gpt_model'
            # Opus is a separate reference. No Sonnet-to-Opus upgrade effect is estimated.
            if family == 'gpt':
                report['third_minus_new'] = task_interval([t['third']['gain'] - t['new']['gain'] for t in tasks])
                report['third_minus_old'] = task_interval([t['third']['gain'] - t['old']['gain'] for t in tasks])
        result[split] = report
    return result


def original(path=DATA):
    """Recalculate the 0.10.0 prefix without using omissions from the two extra models."""
    with path.open('rb') as stream:
        prefix = b''.join(itertools.islice(stream, 648))
    m.fail(hashlib.sha256(prefix).hexdigest() == ORIGINAL_SHA, 'Original four-model evidence changed')
    qs = m.tasks(m.BASE/'tasks.json')
    groups, missing = validate(itertools.islice(m.iter_records(path), 648), qs)
    omitted = {(r['task_id'], r['trial']) for r in missing}
    report = dict(source=SOURCE, date=DATE, settings=CONFIG, sha256=ORIGINAL_SHA, missing=missing,
                  planned=648, observed=648-len(missing), common_blocks=54-len(omitted),
                  pairs={name: score(group, qs, omitted, name) for name, group in groups.items()})
    m.fail(m.digest(m.compact(brief(report))+'\n') == ORIGINAL_SUMMARY, 'Earlier summary changed')
    return report


def compute(path=DATA):
    historic = original(path)
    qs = m.tasks(m.BASE/'tasks.json')
    groups, missing = validate(m.iter_records(path), qs, expanded=True)
    omitted = {(r['task_id'], r['trial']) for r in missing}
    return dict(source=SOURCE, date=DATE, settings=CONFIG, sha256=m.sha(path), missing=missing,
                planned=972, observed=972-len(missing), common_blocks=54-len(omitted),
                pairs={name: score(group, qs, omitted, name, True) for name, group in groups.items()},
                original=historic)


def render(result):
    safe = m.compact(result).replace('<', r'\u003c').replace('\u2028', r'\u2028').replace('\u2029', r'\u2029')
    return 'window.A02_COHORT = ' + safe + ';\n'


def brief(result):
    out = {key: value for key, value in result.items() if key not in ('pairs', 'original')}
    versions = POINTS if 'original' in result else VERSIONS
    if 'original' in result:
        out['original'] = brief(result['original'])
    for name, pair in result['pairs'].items():
        desc = out[name] = {}
        for v in versions:
            r = next(r for r in pair['records'] if r['version'] == v)
            desc[v] = {k: r[k] for k in ('model_requested', 'model_returned')}
        for split in ('main', 'holdout'):
            s = pair[split]
            desc[split] = {k: s[k] for k in ('n', 'delta', 'gains', 'flips', 'majority', 'per_run_gain',
                                                'planned_blocks', 'common_blocks', 'raw')}
            for k in ('third_role', 'third_minus_new', 'third_minus_old'):
                if k in s:
                    desc[split][k] = s[k]
            desc[split]['cells'] = {
                label: {k: cell[k] for k in ('passed', 'attempts', 'errors', 'fence_only_extra', *USAGE, 'cached_tokens_rows')}
                for label, cell in s['cells'].items()
            }
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--view', type=Path, help='Write a new browser data file. Refuse to overwrite.')
    p.add_argument('--original', action='store_true', help='Replay the unchanged four-model cohort only.')
    args = p.parse_args()
    report = original() if args.original else compute()
    if args.view:
        with args.view.open('x', encoding='utf8') as output:
            output.write(render(report))
    print(m.compact(brief(report)))
