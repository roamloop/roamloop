"""Print one auditable example, the observed funnel and the cache break-even points."""
from __future__ import annotations
from argparse import ArgumentParser, ArgumentTypeError
from decimal import Decimal, InvalidOperation
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import breadth
from rank_replay import recount
from score_routes import (RECORDS, ORDERS, TASKS, aid, answered, evaluate, from_json, read_journals,
                          require, sha)


def load(path):
    return from_json(path.read_bytes())


def measure():
    saved = RECORDS/'responses'
    meta, code, logs = read_journals(saved)
    checks = load(RECORDS/'input_checks.json')
    primary, _ = evaluate(meta, code, logs, checks)
    primary['journals'] = {key:sha((saved/(key+'.jsonl')).read_bytes()) for key in logs}
    require(primary == load(RECORDS/'scores.json'), 'Recount differs from published scores')
    follow = breadth.score(RECORDS/'breadth')
    wider = breadth.expand(RECORDS/'breadth',meta,logs)
    other = load(RECORDS/'breadth/checks.json')
    old, new = logs['search-forward'], wider['search-forward']
    ix = next(i for i,r in enumerate(old) if r['case']=='C19' and r['lang']=='en')
    target = TASKS['C19'][2]
    three, ten = old[ix], new[ix]
    # Eligible means the picker recorded a tool on the returned slate.
    picked = [answered(r) for order in ORDERS for r in logs['search-'+order] if r['recorded']]
    valid = sum(checks['verdicts'][aid(obj)] is True for obj in picked)
    requests = []
    for row, ref in [(three,checks),(ten,other)]:
        obj = answered(row)
        requests.append(dict(candidates=row['slate'], proposed=obj,
                             valid=ref['verdicts'][aid(obj)], recorded=row['recorded']))
    search = primary['by_arm']['search']
    rank = recount(load(RECORDS/'routing.json')['rows'],load(HERE/'cases.json'))
    settings = load(RECORDS/'overview.json')
    require(all(settings['routes'][lang]['top3']==count for lang,count in rank['top_k'].items()),
            'Candidate counts drifted')
    return dict(
        example=dict(case='C19/en/forward', task=TASKS['C19'][0], target=target,
                     query=from_json(three['steps'][0]['response'])['query'], top3=requests[0],
                     top10=requests[1], new_rank=ten['slate'].index(target)+1),
        search=dict(n=search['n'],recorded=len(picked),valid=valid,wrong_tool=len(picked)-search['selected'],
                    wrong_arguments=search['stages']['arguments'],match=search['match']),
        metadata={k:settings[k] for k in ('tools','servers','full','trim','erased','encoding')},
        primary=primary['by_arm'],top10=follow['totals'],gained=len(follow['change']['gain']),
        lost=len(follow['change']['loss']),reruns=follow['selection_repeats'],lexical=rank)


def comparison(arms, r, output):
    """r is the price fraction retained for actually reused tokens, never a hit rate."""
    static, dynamic = arms['trim'], arms['search']
    def linear(arm, per_match):
        divisor = arm['match'] if per_match else 1
        return ((arm['in']-arm['reused']+output*arm['out'])/divisor,
                Decimal(arm['reused'])/divisor)
    def units(arm):
        base, slope = linear(arm,False)
        return base+r*slope
    def threshold(per_match):
        b1,m1 = linear(static,per_match)
        b2,m2 = linear(dynamic,per_match)
        return (b2-b1)/(m1-m2) if m1 != m2 else None
    return dict(trim=units(static), search=units(dynamic), total_equal_at=threshold(False),
                per_match_equal_at=threshold(True))


def price_value(text):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ArgumentTypeError('Use a decimal such as 0.001 for 0.1%') from None
    if not value.is_finite():
        raise ArgumentTypeError('Use a finite decimal')
    return value


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--cached',type=price_value,default=Decimal('0'),help='Reused input price / fresh price (0 to 1)')
    p.add_argument('--output-price',type=price_value,default=Decimal('1'),help='Output price / fresh price')
    p.add_argument('--json',action='store_true')
    args=p.parse_args()
    if not (args.cached.is_finite() and args.output_price.is_finite() and 0<=args.cached<=1 and 0<=args.output_price<=1000):
        p.error('Use a cached fraction in 0..1 and an output multiplier in 0..1000')
    data=measure()
    costs=comparison(data['primary'],args.cached,args.output_price)
    data['pricing']=dict(cached=args.cached, output_price=args.output_price, **costs)
    if args.json:
        print(json.dumps(data,indent=2,default=str))
        return
    ex=data['example']
    print('C19 / English / original order. Recorded locally. No business tool ran.')
    print(ex['task'])
    print('Query',repr(ex['query']))
    print('First three',', '.join(ex['top3']['candidates']))
    for n in (3,10):
        obs=ex['top'+str(n)]
        print(f"Top {n:>2}  schema={obs['valid']}  {json.dumps(obs['proposed'],ensure_ascii=False)}")
    print(f"Target rank {ex['new_rank']}. The top-10 selection was an exploratory follow-up.")
    print('\nQwen3-4B-Instruct-2507 4-bit. 24 tasks x 2 languages x 2 orderings.')
    print('Search counts',data['search'])
    for name,arm in [*data['primary'].items(),('top10*',data['top10'])]:
        print(f"{name:7} {arm['match']:2}/{arm['n']} matched, {arm['all_tokens']:>9,} total input + output")
    print(f"* Gained {data['gained']}, lost {data['lost']}, {data['reruns']} new selection calls.")
    print(f"\nReused input costs {args.cached:.4%} of fresh input. Output costs {args.output_price}x.")
    print(f"Equivalent units across all attempts   trim {costs['trim']:,.2f}   search {costs['search']:,.2f}")
    for name in ('total_equal_at','per_match_equal_at'):
        x=costs[name]
        print(name, f'{x:.6%}' if x is not None and 0<=x<=1 else 'no crossing in range')
    print('\nSeparate keyword retrieval, without a model. Original EN/ZH top three', data['lexical']['top_k'])
    print('Chinese-only hits',', '.join(data['lexical']['paired']['zh_only']))


if __name__=='__main__':
    main()
