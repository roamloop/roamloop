"""Produce tables by distinct request, preserve both orderings and feed the shared evidence format."""
import itertools,random,json,sys,argparse
from pathlib import Path
from collections import Counter,defaultdict
from full_schema import report
from diagnose import ROOT,key,pack,check
import evidence

def stats(cases,rows):
    n=len(rows);ids={r['id']for r in rows}
    groups=defaultdict(list)
    out={'pairs':n,'tasks':len(ids)}
    for side in ('before','after'):
        values=[r[side]for r in rows]
        s={k:sum(v['stages'][k]is True for v in values)for k in ['discover','choose','arguments','invoke','deliver']}
        s['valid_after_choice']=sum(v['stages']['choose']and v['stages']['arguments']is True for v in values)
        s['exposure']=sum(cases[r['id']]['change']['name']in r[side]['candidates']for r in rows)
        s['accepted_out_of_scope']=sum(v['choice']is not None and v['args']is not None for v in values)if rows and not cases[rows[0]['id']]['allow']else None
        s['diagnoses']=dict(Counter(v['reason']for v in values if v['reason']))
        for k in ('input_tokens','output_tokens','elapsed_ms'):
            s[k]=sum(v[k]for v in values)if all(type(v.get(k))==int for v in values)else None
        out[side]=s
    for r in rows:
        groups[r['id']].append(int(r['after']['stages']['deliver'])-int(r['before']['stages']['deliver']))
    swing={k:sum(v)/len(v)for k,v in groups.items()}
    out.update(saved=sum(g.count(1)for g in groups.values()),lost=sum(g.count(-1)for g in groups.values()),
               saved_both=[k for k,val in swing.items()if val==1 and len(groups[k])==2],
               lost_both=[k for k,val in swing.items()if val==-1 and len(groups[k])==2],
               mean=sum(swing.values())/len(swing)if swing else None,reversals=[k for k,g in groups.items()if -1 in g and 1 in g])
    # A sensitivity check by family. Do not infer population significance from eight self-authored families.
    areas=sorted({q['family'] for q in cases.values()})
    def omit(f):
        rest=[v for k,v in swing.items()if cases[k]['family']!=f]
        return sum(rest)/len(rest)if rest else None
    out['omit_family']={f:omit(f)for f in areas if f in {cases[k]['family']for k in ids}}
    return out
def metrics(data):
    cases={c['id']:c for c in data['cases']}
    out={}
    for s in data['sources']:
        for mode,split,purpose in itertools.product(['search','all'],['main','holdout','combined'],['delivery','refusal']):
            records=[r for r in s['rows']if r['route']==mode and (split=='combined'or cases[r['id']]['split']==split)
                     and bool(cases[r['id']]['allow'])==(purpose=='delivery')]
            if records:out['/'.join([s['id'],mode,split,purpose])]=stats(cases,records)
    return out
def generate_events(data,folder):
    cases={c['id']:c for c in data['cases']}
    out=[]
    for source in data['sources'][1:]:
        ix=source['id']
        file=('choice'if ix=='trial' else 'full')+'.jsonl'
        journal=[json.loads(s) for s in (folder/file).read_text('utf-8').splitlines()if s.strip()]
        by_key={tuple(r['meta'][k]for k in ['id','route','order','arm']):r for r in journal}
        for row in source['rows']:
            for arm in ('before','after'):
                x=row[arm];case=cases[row['id']];order=row['order'];route=row['route']
                trial=by_key[(row['id'],route,order,arm)]
                sig=trial['meta']['task_hash']
                check(sig==key(case),'case changed')
                # First two collections predate per-request timestamps. The origin is the frozen run manifest creation time.
                stamp='2026-12-26T07:44:27Z'if ix=='trial'else '2026-12-26T07:49:54Z'
                fields=dict(arm=arm,route=route,presentation=ix,order=order,category='delivery'if case['allow']else 'refusal',
                            split=case['split'],time_basis='request'if 'started_at'in trial else'batch',
                            duration_basis='model_generation',selected=x['choice'])
                event=evidence.make(component='A07',task_id=row['id'],provider=source['id'],version='1.0.0',
                    family=case['family'],input_hash=sig,source=source['kind'],stages=x['stages'],
                    started_at=trial.get('started_at',stamp),duration_ms=x['elapsed_ms'],constraints=fields,
                    model_requested=source['requested'],model_returned=trial.get('model_returned'),
                    run_id=key([ix,row['id'],route,order,arm,trial['job_hash']])[:32],
                    charge=dict(micros=0,currency='LOCAL',basis='external_zero'),
                    evidence=['evidence/'+file,'evidence/metrics.json'])
                out.append(event)
    check(len({x['run_id']for x in out})==len(out),'duplicate event')
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path)
    opt=p.parse_args();f=ROOT/'evidence'
    data=report(f/'choice.jsonl',f/'full.jsonl')
    results=metrics(data)
    if opt.out:
        events=generate_events(data,f)
        opt.out.mkdir(parents=True,exist_ok=True)
        with (opt.out/'metrics.json').open('x',encoding='utf-8')as w:w.write(pack(results)+'\n')
        with (opt.out/'events.jsonl').open('x',encoding='utf-8')as w:w.writelines(pack(x)+'\n' for x in events)
    for k,x in results.items():
        if 'combined/delivery' in k:
            print(k,*[x[v]['deliver']for v in ['before','after']],x['saved'],x['lost'],x['saved_both'],x['reversals'])
