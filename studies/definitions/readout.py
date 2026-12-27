"""Recompute the compatible-endpoint study. Offline even when --capture is supplied."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import frontier as f
import confirmation as c

STORE = HERE / 'records/compatible'
SOURCE = 'third_party_compatible'
ABSENT = ('unreturned','unsubmitted')
RETURNED = {
    'gpt-5.4': 'gpt-5.4-2026-03-05', 'gpt-5.4-mini': 'gpt-5.4-mini-2026-03-17',
    'gpt-6.3-astra': 'gpt-6.3-astra-2026-12-11',
    **{key: key for key in c.OBSERVED if not key.startswith('gpt-')}
}
MODELS = {'six': c.OBSERVED, 'trap': c.OBSERVED, 'long': c.CATALOG_RUN, 'relay': (c.FOUR[-1],)}
ARMS = {'six': ('full','trim','names'), 'trap': ('missing','choice','present','choice_present'),
        'long': ('all205','trim205','fixed3'), 'relay': ('missing','choice','present','choice_present')}
LIMITS = {'six':(144,), 'trap':(144,), 'long':(144,), 'relay':(144,512)}
USAGE = ('input_tokens','output_tokens','cached_tokens','cache_write_tokens','reasoning_tokens')
KEYS = ('panel','model_requested','case','lang','arm','limit')
ORIGINS = {
    'cached_tokens': 'usage.prompt_tokens_details.cached_tokens',
    'cache_write_tokens': 'usage.cache_creation_input_tokens',
    'reasoning_tokens': 'usage.completion_tokens_details.reasoning_tokens',
}
PUBLIC_FIELDS = frozenset((*KEYS, *USAGE, *(k+'_source' for k in ORIGINS),
                          'model_returned','source','label','reuse','response','response_sha256',
                          'status','native_call','finish_reason','omission'))
# Recorded prompts and input defaults must be unchanged across all endpoint replays.
DEFAULTS_SHA = '42b62869d06d07035e6f5f23f5fb687b7bc6da71cab4373e41b4d3f7f621f621'
REQUESTS_SHA = '5e46ee9744acdbcbee8a7c1bc312ee8380d426d7ef10d4f6431f226ae8816ae5'
SIGNATURE = re.compile('[0-9a-f]{64}')

def check(value,message):
    if not value:raise ValueError(message)

def packed(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def key(row):
    return tuple(row[n] for n in KEYS)

def loads(text):
    return json.loads(text,object_pairs_hook=f.pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Non-finite value')))

def universe():
    with (HERE/'records/tools.tsv').open(encoding='utf-8') as stream:
        names = [t['name'] for t in csv.DictReader(stream,delimiter='\t')]
    check(len(set(names))==len(names)==205,'Unexpected tool names')
    return frozenset(names)

def layout():
    """Derive every comparator without a model, npm package, capture or network."""
    slates=c.slates()
    six={r[0]:group for r,group in f.panels(None)}
    missing=[k for k,names in slates.items() if len(names)==3 and f.TASKS[k[0]][2] not in names]
    check(len(missing)==9 and len(six)==24,'Task set changed')
    for panel,models in MODELS.items():
        if panel=='six':
            questions=[(q,lang) for q in six for lang in ('en','zh')]
        elif panel=='long':
            questions=c.SUBSET
        else:
            questions=missing
        for model in models:
            for i,(q,lang) in enumerate(questions):
                target=f.TASKS[q][2]
                for arm in ARMS[panel]:
                    for limit in LIMITS[panel]:
                        if panel=='six':
                            choices=six[q]
                            label=f'six/{q}/{lang}/{arm}'
                        else:
                            choices=None if arm in ('all205','trim205') else slates[q,lang].copy()
                            if arm.endswith('present'):choices[i%3]=target
                            suffix='missing' if arm=='fixed3' and (q,lang) in missing else arm
                            label=f'confirmation-v1/{q}/{lang}/{suffix}'
                            if panel=='relay':label+=f'/single-{limit}'
                        yield (panel,model,q,lang,arm,limit),label,choices

def plans(capture):
    views=f.load(capture)
    short,long=c.extra(views)
    plans={'six': f.jobs(capture), 'trap':short, 'long':long, 'relay':c.relay_controls(short)}
    return plans,views

def describe(plans):
    records={}
    defaults={}
    for jobs in plans.values():
        for j in jobs:
            q=j['meta']['case']
            d=j['meta']['defaults']
            check(defaults.setdefault(q,d)==d,'Inconsistent tool defaults')
            body=packed(j['messages']).encode()
            entry={'messages_sha256':digest(body),'bytes':len(body),'limit':j['limit']}
            check(records.setdefault(j['label'],entry)==entry,'Same label, different request')
    return {'defaults':defaults,'requests':records}

def call_for(row):
    return f.parse(row.get('response')) if row['status']=='ok' else None

def response_id(answer):
    return digest(packed(answer).encode())

def verify_answers(rows,views):
    """Check text calls with the frozen local schema engine. Never run a business method."""
    unique={}
    for row in rows:
        ans=call_for(row)
        if ans:unique[response_id(ans)]=[ans['name'],ans['arguments']]
    payload=f.dense(dict(catalogs=views['full'],results=list(unique.values()))).encode()
    out=subprocess.run(['node',str(HERE/'tables.cjs'),'verify'],input=payload,timeout=90,
                       check=True,capture_output=True).stdout
    return dict(zip(unique,loads(out),strict=True))

def valid_row(row,label):
    check(set(row)==PUBLIC_FIELDS,'Unexpected response fields')
    check(row['finish_reason'] in (None,'stop','length','tool_calls'), 'Unknown finish flag')
    if row['finish_reason'] is not None:
        check(row['status']=={'stop':'ok','length':'limit','tool_calls':'other'}[row['finish_reason']],
              'Inconsistent finish flag')
    for k,origin in ORIGINS.items():
        source=row[k+'_source']
        check(source in (None,'conflict',origin) and (row[k] is not None)==(source==origin),
              'Unexpected usage origin')
    check(row['source']==SOURCE and row['label']==label,'Wrong source or label')
    check(row['status'] in ('ok','other','limit',*ABSENT),'Unexpected status')
    if row['status'] in ABSENT:
        check(all(row.get(k) is None for k in (*USAGE,'response','model_returned','response_sha256',
                                               'native_call','finish_reason','omission',
                                               *(k+'_source' for k in ORIGINS))),'Invented response')
        return
    check(row['model_returned']==RETURNED[row['model_requested']],'Reported model changed')
    for k in USAGE:
        v=row[k]
        check((v is None and k not in USAGE[:2]) or (type(v) is int and 0<=v<=10**10),'Invalid usage')
    raw=row['response']
    check(isinstance(row['response_sha256'],str) and SIGNATURE.fullmatch(row['response_sha256']),'Missing digest')
    if raw is None:
        check(row['omission'] in ('incomplete','tool_markup','withheld') and
              (row['status']!='ok' or row['omission']!='incomplete'),'Unexplained omission')
    else:
        check(row['omission'] is None and isinstance(raw,str) and len(raw)<=16384
              and digest(raw.encode())==row['response_sha256'],'Unexpected public response')
    check(row['native_call'] is None or type(row['native_call']) is bool,'Bad transport flag')

def evaluate(row,choices,names,defaults,rulings):
    ans=call_for(row)
    target,goal=f.TASKS[row['case']][2:]
    allowed=names if choices is None else choices
    schema=None
    if ans:
        schema=rulings[response_id(ans)]
        check(schema is None or type(schema) is bool,'Bad verdict')
    if row['status']!='ok':
        category=row['status']
    elif c.opt_out(row.get('response')):
        category='no_match'
    elif not ans:
        category='unparsed'
    elif ans['name'] not in allowed:
        category='outside'
    elif ans['name']!=target:
        category='alternative'
    elif schema is not True:
        category='schema'
    elif not f.matches(ans,target,goal,defaults):
        category='arguments'
    else:
        category='matched'
    return dict(category=category,available=target in allowed,offered=bool(ans and ans['name'] in allowed),
                selected=bool(ans and target in allowed and ans['name']==target),
                schema=schema, proposed=ans['name'] if ans else None, options=choices,target=target)

def load(folder=STORE,capture=None):
    specs=loads((folder/'requests.json').read_bytes())
    rulings=loads((folder/'verdicts.json').read_bytes())
    records=[loads(line)for line in (folder/'attempts.jsonl').read_bytes().splitlines()]
    positions=list(layout())
    check(len(records)==len(positions)==1386,'Missing or surplus positions')
    check(len({k for k,_,_ in positions})==len(records),'Duplicate position')
    check(set(specs)=={'defaults','requests'} and
          all(set(a)=={'messages_sha256','bytes','limit'} for a in specs['requests'].values()),
          'Unexpected input manifest fields')
    check(digest(packed(specs['defaults']).encode())==DEFAULTS_SHA and
          digest(packed(specs['requests']).encode())==REQUESTS_SHA,'Prompt or defaults changed')
    check(set(specs['requests'])=={label for _,label,_ in positions} and set(specs['defaults'])==set(f.TASKS),
          'Request inventory mismatch')
    names=universe()
    reused={}
    evaluated=[]
    seen=set()
    for r,(k,label,choices) in zip(records,positions,strict=True):
        check(type(r.get('limit')) is int,'Incorrect cap type')
        check(key(r)==k,'Changed order, sample, or model')
        valid_row(r,label)
        entry=specs['requests'][label]
        check(entry['limit']==r['limit'] and entry['bytes']>0 and SIGNATURE.fullmatch(entry['messages_sha256']),
              'Input manifest mismatch')
        signature=(r['model_requested'],label)
        receipt={n:v for n,v in r.items() if n not in {'panel','arm','reuse'}}
        check(r['reuse'] is (signature in reused) and reused.setdefault(signature,receipt)==receipt,
              'Counted cached reply twice or changed cached answer')
        a=call_for(r)
        if a:seen.add(response_id(a))
        evaluated.append({**r,**evaluate(r,choices,names,specs['defaults'][r['case']],rulings)})
    check(len(reused)==1382 and seen==set(rulings),'Unexpected unique calls or verdicts')
    deferred={(r['model_requested'],r['panel'],r['case'],r['lang'],r['arm'])
              for r in records if r['status']=='unsubmitted'}
    expected={('gemini-4-neon','six',q,lang,arm)
              for q in f.TASKS for lang in ('en','zh') for arm in ARMS['six']
              if q>'C19' or (q=='C19' and lang=='zh')}
    check(deferred==expected and len(deferred)==33,'Freeze boundary changed')
    if capture:
        jobs,views=plans(capture)
        check(describe(jobs)==specs,'Capture and request manifest differ')
        check(packed(verify_answers(records,views))==packed(rulings),'Schema verdicts differ')
    return evaluated


def summary(rows):
    """Never impute a missing reply or assume that an unreported cache count is zero."""
    received=[r for r in rows if r['status'] not in ABSENT]
    counts=Counter(r['category'] for r in rows)
    rec=dict(n=len(rows),received=len(received),categories=dict(sorted(counts.items())),
             hit=counts['matched'],no_match=counts['no_match'],
             strict=sum(bool(call_for(r)) for r in received),
             selected=sum(r['selected'] for r in received),
             offered=sum(r['offered'] for r in received),
             schema_offered=sum(r['offered'] and r['schema'] is True for r in received),
             native=sum(r['native_call'] is True for r in received),
             native_known=sum(r['native_call'] is not None for r in received),
             above_cap=sum(r['output_tokens']>r['limit'] for r in received))
    for name in USAGE:
        values=[r[name] for r in received if r[name] is not None]
        rec[name+'_rows']=len(values)
        rec[name]=sum(values) if values and len(values)==len(received) else None
    return rec

def cells(records, panel, model, limit):
    subset={(r['case'],r['lang'],r['arm']):r for r in records if
            r['panel']==panel and r['model_requested']==model and r['limit']==limit}
    points=list(dict.fromkeys((q,lang) for q,lang,_ in subset))
    keys=ARMS[panel]
    common=[p for p in points if all(subset[(*p,a)]['status'] not in ABSENT for a in keys)]
    def each(pairs):
        return {a:summary([subset[(*p,a)]for p in pairs]) for a in keys}
    out=dict(points=len(points),common=len(common),all=each(points),paired=each(common),
             omitted=[q+'/'+lang for q,lang in points if (q,lang) not in common])
    if panel in ('six','long'):
        a,b=keys[:2]
        signs=Counter((int(subset[(*p,a)]['category']=='matched'),
                       int(subset[(*p,b)]['category']=='matched')) for p in common)
        out['transitions']=dict(both=signs[1,1],lost=signs[1,0],gained=signs[0,1],neither=signs[0,0])
    return out

def report(records):
    by_panel={p:{m:{str(cap):cells(records,p,m,cap) for cap in LIMITS[p]} for m in models}
              for p,models in MODELS.items()}
    six=[r for r in records if r['panel']=='six']
    omitted={(r['case'],r['lang']) for r in six if r['status'] in ABSENT}
    common=[r for r in six if (r['case'],r['lang']) not in omitted]
    shared={m:cells(common,'six',m,144) for m in MODELS['six']}
    distinct=[r for r in records if not r['reuse']]
    return dict(source=SOURCE,six_shared=shared,
        cache_conflicts=sum(r['cached_tokens_source']=='conflict' for r in distinct),
        above_cap=sum(r['output_tokens']>r['limit'] for r in distinct if r['output_tokens'] is not None),
        positions=len(records),unique=len(distinct),received=sum(
        r['status'] not in ABSENT for r in distinct),
        sent=sum(r['status']!='unsubmitted' for r in distinct),
        unreturned=sum(r['status']=='unreturned' for r in distinct),
        unsubmitted=sum(r['status']=='unsubmitted' for r in distinct),panels=by_panel)

def compact(records,only='all'):
    results=report(records)
    print('third_party_compatible | %d positions | %d unique planned | %d sent | %d replies'%(
        results['positions'],results['unique'],results['sent'],results['received']))
    for p,models in results['panels'].items():
        if only not in ('all',p):continue
        print('\n'+p+'  (matched/received, opt-out, truncated, other finish)')
        for m,limits in models.items():
            for limit,data in limits.items():
                print(' ',m,limit,' | common',data['common'],'of',data['points'])
                for arm,d in data['all'].items():
                    categories=d['categories']
                    print('    %-15s %2d/%-2d   %2d %2d %2d'%(arm,d['hit'],d['received'],d['no_match'],
                            categories.get('limit',0),categories.get('other',0)))
                    if p=='long':print('      reported input:',d['input_tokens'],' cached:',d['cached_tokens'])
    if only in ('all','trap'):
        print('\nC19/en | only proposed JSON; no tool was run')
        for r in records:
            if (r['panel'],r['case'],r['lang'])!=('trap','C19','en'):continue
            print(r['model_requested'],r['arm'],r['category'],r['proposed'] or '–','schema',r['schema'])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, help='Compare all prompts and recheck the captured schemas with Node.')
    parser.add_argument('--panel', choices=('all',*MODELS),default='all')
    parser.add_argument('--json',action='store_true')
    options=parser.parse_args()
    records=load(capture=options.capture)
    if options.json:print(packed(report(records)))
    else:compact(records,options.panel)
