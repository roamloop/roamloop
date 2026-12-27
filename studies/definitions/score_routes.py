"""Replay the fixed, bilingual routing study. No model, network or package installs by default."""
from __future__ import annotations
import argparse, hashlib, json, subprocess, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frontier import TASKS, defaults, dense, load, matches, pairs, parse, sha
from local_routes import ARMS, read_one, tasks

RECORDS = HERE / 'records'
ORDERS = ('forward', 'reverse')
KEYS = [(k, lang) for k, lang, _ in tasks()]
FILES = {'cases':'cases.json', 'generation_source':'local_model.py',
         'route_source':'local_routes.py', 'frontier_source':'frontier.py'}
MODES = ('search', 'both')

def require(cond, message):
    if not cond:
        raise ValueError(message)

def from_json(data):
    return json.loads(data, object_pairs_hook=pairs,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError('non-finite value')))

def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)+'\n'

def read_journals(folder):
    out = {}
    checks = {k: sha((HERE/f).read_bytes()) for k, f in FILES.items()}
    shared, cm = None, None
    for arm in ARMS:
        for order in ORDERS:
            key = f'{arm}-{order}'
            path = folder / (key+'.jsonl')
            meta, *rows = map(from_json, path.read_bytes().splitlines())
            require(meta['arm']==arm and meta['order']==order, 'wrong arm/order: '+key)
            require(meta['source']=='local_weights' and meta['model_returned'] is None, 'source mismatch')
            require(all(meta.get(k)==h for k,h in checks.items()), 'source drift in '+key)
            ident = {k:v for k,v in meta.items() if k not in
                     ('arm','order','transform_source','code_mode','meta_digest')}
            if shared is None:
                shared = ident
            require(shared==ident, 'runtime or catalog changed between trials')
            if arm in MODES:
                check = {k:meta[k] for k in ('transform_source','code_mode','meta_digest')}
                require(check['transform_source']==sha((HERE/'code_layer.py').read_bytes()), 'CodeMode drift')
                if cm is None:
                    cm = check
                require(cm==check, 'CodeMode environments differ')
            require([(r['case'],r['lang']) for r in rows]==KEYS, 'missing or repeated task in '+key)
            for row in rows:
                steps, slate = row['steps'], row['slate']
                require(isinstance(row['recorded'],bool), 'missing receipt')
                if arm in ('full', 'trim'):
                    require(slate is None and len(steps)==1, 'unexpected two-turn full catalog')
                else:
                    require(isinstance(slate,list) and len(slate)<= (1 if arm=='index' else 3)
                            and len(slate)==len(set(slate)), 'bad slate')
                    require(len(steps)==1+int(bool(slate)), 'missing result or selection')
                for s in steps:
                    require(s['status'] in ('ok','limit') and 0<=s['prefix_tokens']<s['input_tokens']
                            and 0<s['output_tokens']<=144, 'invalid token accounting')
            out[key] = rows
    return shared, cm, out

def answered(row):
    last = row['steps'][-1]
    if row['slate']==[] or last['status']!='ok':
        return None
    return parse(last['response'])

def aid(obj):
    return sha(dense([obj['name'], obj['arguments']]).encode())

def check_inputs(catalog, journals):
    views = load(catalog)
    names = [t['name'] for t in views['full']]
    require(len(set(names))==len(names)==205, 'unexpected population')
    checks = {}
    for rows in journals.values():
        for row in rows:
            answer = answered(row)
            if answer:
                checks[aid(answer)] = [answer['name'], answer['arguments']]
    all_tests = list(checks.values()) + [[n,goal] for _,_,n,goal in TASKS.values()]
    def verify(arm):
        payload = dense({'catalogs':views[arm], 'results':all_tests}).encode()
        proc = subprocess.run(['node',str(HERE/'tables.cjs'),'verify'], input=payload,
                              stdout=subprocess.PIPE,check=True,timeout=45)
        return from_json(proc.stdout)
    raw, trimmed = verify('full'), verify('trim')
    require(len(raw)==len(all_tests) and all(x is True for x in raw[len(checks):]),'a control failed')
    require(raw==trimmed, 'schema projection affected a recorded input')
    wanted = {x[2] for x in TASKS.values()}
    return {'views':sha(dense(views).encode()),'names':names,
            'defaults':{t['name']:defaults(t['inputSchema']) for t in views['full'] if t['name'] in wanted},
            'verdicts':dict(zip(checks,raw))}

def grade(arm,order,row,controls):
    k, lang = row['case'], row['lang']
    _, _, name, goal = TASKS[k]
    slate = row['slate'] if row['slate'] is not None else controls['names']
    require(set(slate)<=set(controls['names']), 'unknown candidate')
    steps = row['steps']
    if arm=='index':
        pick = read_one(steps[0],'name')
        require(slate==([pick] if pick in controls['names'] else []), 'incorrect index lookup')
    if arm in MODES and slate:
        require(read_one(steps[0],'query') is not None,'search without a query')
    response = answered(row)
    available = name in slate
    eligible = bool(response and response['name'] in slate)
    require(row['recorded']==eligible,'missing or unearned recording')
    chosen = bool(eligible and response['name']==name)
    valid = controls['verdicts'][aid(response)] if response else None
    correct = bool(chosen and valid is True and matches(response,name,goal,controls['defaults'][name]))
    status = ('absent' if not available else 'format' if not eligible else 'other' if not chosen
              else 'schema' if valid is not True else 'arguments' if not correct else 'match')
    return {'arm':arm,'order':order,'case':k,'lang':lang,'status':status,
            'turns':len(steps),'in':sum(s['input_tokens'] for s in steps),
            'reused':sum(s['prefix_tokens'] for s in steps),'out':sum(s['output_tokens'] for s in steps),
            'limit':sum(s['status']=='limit' for s in steps)}

def summarize(rows):
    n = len(rows)
    counted = Counter(r['status'] for r in rows)
    valid = counted['match']+counted['arguments']
    totals = {k:sum(r[k] for r in rows) for k in ('in','out','turns','reused','limit')}
    return {'n':n, 'offered':n-counted['absent'],'selected':valid+counted['schema'],
            'valid':valid, 'match':counted['match'], 'stages':dict(counted),
            'all_tokens':totals['in']+totals['out'], **totals}

def compare(a,b):
    require(len(a)==len(b)==len(KEYS)*2,'comparison length')
    wins, losses, net = [], [], Counter()
    for x,y in zip(a,b):
        key = '/'.join(x[k] for k in ('case','lang','order'))
        require(key=='/'.join(y[k] for k in ('case','lang','order')), 'unpaired response')
        delta = int(y['status']=='match')-int(x['status']=='match')
        if delta:
            (wins if delta>0 else losses).append(key)
        net[x['case']]+=delta
    return {'gain':wins,'loss':losses,'net_by_task':dict(net),
            'task_counts':[sum(v>0 for v in net.values()), sum(v==0 for v in net.values()),
                           sum(v<0 for v in net.values())]}

def evaluate(meta,cm,logs,ref):
    require(meta['views']==ref['views'],'incorrect projection')
    totals, parts, by_arm = {}, {}, {}
    for arm in ARMS:
        rows = [grade(arm,order,row,ref) for order in ORDERS for row in logs[f'{arm}-{order}']]
        by_arm[arm]=rows
        totals[arm]=summarize(rows)
        parts[arm]={label:summarize([r for r in rows if r[k]==label])
                    for k,groups in (('lang',('en','zh')), ('order',ORDERS)) for label in groups}
    changes = {a+'-'+b:compare(by_arm[a],by_arm[b])
               for i,a in enumerate(ARMS) for b in ARMS[i+1:]}
    return {'model':meta, 'transform':cm, 'by_arm':totals,'breakdown':parts, 'paired':changes}, by_arm

def run(args):
    meta,cm,logs = read_journals(args.journals)
    controls_path = RECORDS/'input_checks.json'
    ref = check_inputs(args.capture,logs) if args.capture else from_json(controls_path.read_bytes())
    result, _ = evaluate(meta,cm,logs,ref)
    result['journals'] = {k:sha((args.journals/(k+'.jsonl')).read_bytes()) for k in sorted(logs)}
    if args.out:
        require(args.capture,'Use --capture when producing new results')
        args.out.mkdir(parents=True,exist_ok=True)
        for name, obj in (('input_checks.json', ref), ('scores.json', result)):
            with (args.out/name).open('x',encoding='utf8') as f:
                f.write(dump(obj))
    else:
        require(ref==from_json(controls_path.read_bytes()), 'input check record differs')
        require(result==from_json((RECORDS/'scores.json').read_bytes()), 'results differ')
    print('Qwen3-4B-Instruct-2507 4-bit · 24 tasks × 2 languages × 2 orders · local_weights')
    print('method         n   offered    name   valid   match  total tokens     per match')
    for arm,d in result['by_arm'].items():
        cost = f"{d['all_tokens']/d['match']:,.1f}" if d['match'] else '—'
        print(f"{arm:10} {d['n']:5} {d['offered']:9} {d['selected']:7} {d['valid']:7}"
              f" {d['match']:7} {d['all_tokens']:13,} {cost:>13}")
    print('All turns counted. Inputs include reused prefixes. Match means a request at a recorder.')
    print('Schema checks: '+('recomputed on captured definitions' if args.capture else 'replayed from the recorded verdicts'))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture',type=Path,help='recompute input checks on freshly captured, pinned definitions')
    p.add_argument('--journals',type=Path,default=RECORDS/'responses')
    p.add_argument('--out',type=Path,help='write a new result set in an empty directory')
    run(p.parse_args())
