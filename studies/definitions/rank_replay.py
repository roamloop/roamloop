"""Recount bilingual retrieval from fixed slates. Standard library only."""
from __future__ import annotations
from collections import Counter
from itertools import zip_longest
from pathlib import Path
import argparse
import json

HERE = Path(__file__).resolve().parent


def paired(a, b, k=3):
    """Deduplicate while taking one result from each query alternately."""
    merged = dict.fromkeys(t for pair in zip_longest(a, b) for t in pair if t is not None)
    return list(merged)[:k]


def recount(rows, tasks, k=3):
    expected = {r[0]: r[3] for r in tasks}
    slates = {}
    for row in rows:
        key = (row['caseId'], row['lang'])
        top = row['top']
        if (key in slates or key[1] not in ('en','zh') or expected.get(key[0]) != row['expected']
            or len(top) > 5 or len(set(top)) != len(top) or not all(isinstance(n, str) for n in top)):
            raise ValueError('Check recorded candidate names, tasks or languages')
        slates[key] = top
    if len(slates) != 2*len(tasks) or len(expected) != len(tasks):
        raise ValueError('Incomplete bilingual pairs')
    parts = {'both':[], 'en_only':[], 'zh_only':[], 'neither':[]}
    merged = Counter()
    for label, target in expected.items():
        en, zh = (slates[label, lang] for lang in ('en','zh'))
        group = {(True,True):'both',(True,False):'en_only',(False,True):'zh_only',
                 (False,False):'neither'}[target in en[:k],target in zh[:k]]
        parts[group].append(label)
        for name, first, second in [('en_first', en, zh), ('zh_first', zh, en)]:
            merged[name] += int(target in paired(first, second, k))
    language = {s:len(parts['both']) + len(parts[s+'_only']) for s in ('en','zh')}
    return dict(k=k, tasks=len(tasks), top_k=language, paired=parts,
                empty={s:sum(not slates[q,s] for q in expected) for s in language},
                exploratory_interleave=dict(merged), union_up_to_2k=len(tasks)-len(parts['neither']))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--k', type=int, choices=range(1,6), default=3)
    ap.add_argument('--case', help='Display the two original prompts and up to five saved results per prompt')
    args=ap.parse_args()
    tasks=json.loads((HERE/'cases.json').read_bytes())
    def data(name):
        return json.loads((HERE/'records'/name).read_bytes())
    rows=data('routing.json')['rows']
    routes=data('overview.json')['routes']
    report=recount(rows, tasks, args.k)
    if args.k in (3,5):
        for lang, score in report['top_k'].items():
            if (score,report['tasks']) != (routes[lang]['top'+str(args.k)],routes[lang]['n']):
                raise ValueError('Published figures differ')
    if args.case:
        case=next((r for r in tasks if r[0]==args.case),None)
        if case is None:
            ap.error('Unknown case ID')
        report['example']={'case':case[0],'target':case[3],'en':case[1],'zh':case[2],
                           'first_five':{r['lang']:r['top'] for r in rows if r['caseId']==case[0]}}
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
