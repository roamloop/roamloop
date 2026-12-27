"""Give the model column types with or without the actual data. No row reaches the typed-only arm."""
from with_table import m,record,args,Path,SQL_TEXT,grade,pack,key,check
from transpose import edit,Q
import argparse,random,json,sqlite3

def jobs():
    out=[]
    for i,q in Q.items():
        types={k:sorted(set('INTEGER' if type(r[j])==int else 'TEXT' for r in q['rows']))for j,k in enumerate(q['columns'])}
        msg=q['ask']+'\n列与类型 '+m.compact(types)
        for arm in ('sample','types'):
            text=msg+('\n原表 '+m.compact([q['columns'],*q['rows']]) if arm=='sample'else '')
            for seed in m.DEFAULT_SEEDS:
                meta={'id':i,'arm':arm,'seed':seed,'case':m.digest(q)}
                out.append(dict(label='shape-'+i+'-'+arm+'-'+str(seed),meta=meta,seed=seed,limit=384,
                     messages=[{'role':'system','content':SQL_TEXT},{'role':'user','content':text}]))
    random.Random(25711).shuffle(out)
    return out

def score(path):
    trial={j['label']:j for j in jobs()};raw=list(m.iter_records(path))
    check(len(raw)==len(trial) and len({(z['manifest'],z['model_requested'],z.get('model_returned'),z['source'])for z in raw})==1,'Expected one complete, unmixed run.')
    results=[];counts={}
    for z in raw:
        job=trial.pop(z['label'])
        check(key(job)==z['job_hash'] and z['meta']==job['meta'],'Coverage changed.')
        i=z['meta']['id'];arm=z['meta']['arm'];q=Q[i]
        a={**z,'meta':dict(mode='query')}
        grades=[grade(q0,a)for q0 in [q,edit(q,False),edit(q,True)]]
        success=grades[0][0]=='pass'
        stable=all(g=='pass'for g,v in grades)
        row=dict(id=i,arm=arm,seed=z['meta']['seed'],raw=z['response'],grades=grades,passed=success,reusable=stable,
                 input_tokens=z['input_tokens'],output_tokens=z['output_tokens'],elapsed_ms=z['elapsed_ms'])
        results.append(row)
        c=counts.setdefault(q.get('split','main')+'-'+arm,dict(n=0,correct=0,reusable=0))
        c['n']+=1;c['correct']+=int(success);c['reusable']+=int(stable)
    return dict(source=raw[0]['source'],model=raw[0]['model_requested'],model_returned=raw[0].get('model_returned'),sqlite=sqlite3.sqlite_version,counts=counts,records=results)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);args(p);p.add_argument('--score',type=Path)
    m.verify();cfg=p.parse_args()
    if cfg.score:print(pack(score(cfg.score)))
    else:record(jobs(),cfg)
