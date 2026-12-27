"""Run a paired local skill experiment or recompute an imported run. Python 3.10+."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, math, os, random, statistics, sys, time
from collections import Counter,defaultdict
from pathlib import Path

BASE=Path(__file__).resolve().parent
SETTINGS=dict(temperature=0.7,top_p=0.8,top_k=20,max_tokens=128)
DEFAULT_SEEDS=(347,523,887)
WEIGHTS={'old':'e240c0bdc0ebb0681bf0da0f98d9719fd6ebe269a3633f81542c13e81345651d',
         'new':'2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f'}
SYSTEM='你在完成表格交接。严格按当次要求处理。只输出一个 JSON 对象，唯一的键为 "answer"，值为一维数组。不要写解释、标记或计算过程。'
def fail(ok,msg):
    if not ok:raise ValueError(msg)
def compact(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):
    return hashlib.sha256((compact(x)if not isinstance(x,str)else x).encode()).hexdigest()
def sha(p):
    s=hashlib.sha256()
    with open(p,'rb')as f:
        for b in iter(lambda:f.read(1<<20),b''):s.update(b)
    return s.hexdigest()
def no_dup(items):
    obj={}
    for k,v in items:
        fail(k not in obj,'duplicate field');obj[k]=v
    return obj
def parse(s):
    def invalid(n):raise ValueError("not finite")
    return json.loads(s,object_pairs_hook=no_dup,parse_constant=invalid)
def read(p,n=4<<20):
    fail(p.is_file() and p.stat().st_size<=n,'missing or large input')
    return p.read_text('utf-8-sig')
def verify():
    f=BASE/'frozen.json'
    fail(sha(f)=='ae919ca785c605bf7f434a28ecdb12d73f9f7c7ebdb08e2f4a67acafec6bb39f','frozen manifest changed')
    obj=parse(read(f))
    for name,s in obj['sha256'].items():fail(sha(BASE/name)==s,'frozen input changed: '+name)
    return obj
def grade(out,answer):
    try: j=parse(out)
    except (ValueError,TypeError,RecursionError):return 'format'
    if type(j)!=dict or set(j)!={'answer'} or type(j['answer'])!=list:return 'format'
    a=j['answer']
    if len(a)!=len(answer):return 'length'
    if any(type(x)!=type(y) for x,y in zip(a,answer)):return 'type'
    return 'pass' if a==answer else 'value'
def prompt(q,skill):
    return [dict(role='system',content=SYSTEM+('\n\n'+skill.strip() if skill.strip() else '')),
            dict(role='user',content=q['ask']+'\n'+compact([q['columns'],*q['rows']]))]
def tasks(p):
    data=parse(read(p))
    fail(type(data)==list and 0<len(data)<=500,'need 1–500 tasks')
    ids=set()
    for it in data:
        fail(type(it)==dict and all(type(it.get(k))==str and it[k].strip() for k in ('id','family','ask','name')),'missing id/family/name/ask')
        fail(it['id'] not in ids and len(it['id'])<80,'duplicate or long task id')
        ids.add(it['id'])
        fail(it.get('split','main') in ('main','holdout'),'unknown split')
        fail(isinstance(it.get('columns'),list) and len(it['columns'])>0 and all(type(c)==str for c in it['columns']),'invalid headers')
        fail(isinstance(it.get('rows'),list) and all(type(r)==list and len(r)==len(it['columns']) and all(type(v)in(str,int)for v in r)for r in it['rows']),'bad rows')
        fail(type(it.get('answer'))==list and all(type(a)in(str,int) for a in it['answer']),'answer needs strings or integers')
        fail('<|im_' not in compact(it),'do not use template tokens')
    return {d['id']:d for d in data}
def plan(qs,skills,versions,templates,seeds):
    rows=[]
    for t in templates:
        for q in qs.values():
            for arm,s in skills.items():
                msg=prompt(q,s)
                for seed in seeds:
                    pair={'task_id':q['id'],'seed':seed,'template':t,'case_hash':digest(q)}
                    for v,version in versions.items():
                        item={**pair,'version':v,'snapshot':version,'arm':arm,'skill_hash':digest(s),'prompt_hash':digest(msg),'settings':SETTINGS}
                        rows.append({**item,'run_id':digest(item)[:32]})
    random.Random(260126).shuffle(rows)
    return rows
def iter_records(file):
    with file.open('rb') as f:
        for i,line in enumerate(f,1):
            if not line.strip():continue
            fail(len(line)<1<<20,f'row {i} too large')
            try:r=parse(line.decode('utf-8-sig'))
            except (ValueError,RecursionError):raise ValueError(f'invalid JSONL, line {i}')from None
            fail(isinstance(r,dict),f'line {i} must be an object')
            yield r
def validate(rows,qs):
    got={};keys=set();snap={};sk={};versions={};templ={};dups=0
    origin=set();asked={};weight_cfg={}
    for r in rows:
        for f in ['run_id','version','snapshot','task_id','template','arm','status','case_hash','prompt_hash','skill_hash']:
            fail(type(r.get(f))==str and r[f].strip(),'missing '+f)
        rid=r['run_id']
        if rid in got:
            fail(got[rid]==r,'conflicting run_id');dups+=1;continue
        x=r['task_id'];a=r['arm'];v=r['version'];t=r['template']
        src=r.get('source')
        fail(src in ('local_weights','third_party_compatible','local_server','official','fixture'),'unknown origin')
        ref=r.get('endpoint_ref')
        if src in ('third_party_compatible','local_server','official'):
            fail(type(ref)==str and ref and r.get('model_returned')==r['snapshot'],'ambiguous provider or model')
            request=r.get('model_requested')
            fail(type(request)==str and request and asked.setdefault(v,request)==request,'mixed request IDs')
            for k in ('model_body','model_header'):
                fail(r.get(k)in (None,'',r['snapshot']),'conflicting model identifiers')
        if src=='local_weights':
            fail(r.get('model_requested')==r['snapshot'],'mislabeled weights')
            config=tuple(compact(r.get(k))for k in ('runtime','config_hash','weights_sha256'))
            fail(weight_cfg.setdefault(v,config)==config,'changed weights or runtime')
        origin.add((src,ref))
        fail(len(origin)==1,'keep sources and endpoints separate')
        fail(x in qs and digest(qs[x])==r['case_hash'],'unknown or changed task')
        fail(v in ('old','new') and a in ('bare','full','short') and t in ('native','shared'),'bad condition')
        fail(type(r.get('seed'))==int,'seed missing')
        fail(snap.setdefault(v,r['snapshot'])==r['snapshot'],'mixed model snapshots')
        fail(sk.setdefault(a,r['skill_hash'])==r['skill_hash'],'mixed skill revisions')
        fail(templ.setdefault((x,a),r['prompt_hash'])==r['prompt_hash'],'different prompts')
        fail(versions.setdefault(t,compact(r.get('settings')))==compact(r.get('settings')),'settings differ within comparison')
        key=(t,v,a,x,r['seed'])
        fail(key not in keys,'duplicate observation');keys.add(key)
        fail(r['status'] in ['ok','timeout','limit','rejected','error'],'unknown status')
        fail(isinstance(r.get('response'),str),'response must be a string')
        for f in ['elapsed_ms','input_tokens','output_tokens','human_actions','fee_micros']:
            z=r.get(f);fail(z is None or type(z)==int and 0<=z<10**12,'invalid '+f)
        if r.get('fee_micros') is not None:fail(r.get('currency')in['CNY','USD','EUR','LOCAL'],'currency needed')
        got[rid]=r
    fail(got,'no records')
    if len(snap)==2:fail(snap['old']!=snap['new'],'identical versions')
    checked=[]
    for r in got.values():
        g=grade(r['response'],qs[r['task_id']]['answer']) if r['status']=='ok' else r['status']
        checked.append({**r,'reason':g,'passed':g=='pass'})
    return checked,dups
def ci(values,b=10000,seed=1226):
    if not values:return None
    s=sum(values)/len(values)
    if len(values)<2:return {'value':s,'interval':None,'tasks':len(values)}
    rng=random.Random(seed)
    vals=sorted(sum(rng.choices(values,k=len(values)))/len(values)for _ in range(b))
    return {'value':s,'interval':[vals[int(b*.025)],vals[math.ceil(b*.975)-1]],'tasks':len(values)}
def matrix(rows,qs,split='main',template='native',repeats=3):
    ids=[k for k,q in qs.items()if q.get('split','main')==split]
    rows=[r for r in rows if r['template']==template and r['task_id']in ids]
    groups=defaultdict(dict)
    for r in rows:groups[r['task_id'],r['version'],r['arm']][r['seed']]=r
    cells={}
    for v in ['old','new']:
        for a in ['bare','full','short']:
            c=[r for r in rows if r['arm']==a and r['version']==v]
            if not c:continue
            def total(k):
                return sum(r[k]for r in c) if all(r.get(k)is not None for r in c) else None
            cur=set(r.get('currency')for r in c)
            cells[v+'_'+a]={'attempts':len(c),'passed':sum(r['passed']for r in c),'errors':dict(Counter(r['reason']for r in c if not r['passed'])),
                 **{k:total(k)for k in ['human_actions','input_tokens','output_tokens','elapsed_ms']},
                 'fee_micros':total('fee_micros')if len(cur)==1 else None,'currency':next(iter(cur))if len(cur)==1 else None}
    per=[];gains=defaultdict(list);both=[]
    for x in ids:
        p={'id':x}
        for v in ['old','new']:
            f=groups[x,v,'full'];b=groups[x,v,'bare']
            if len(b)!=repeats or b.keys()!=f.keys():continue
            differences=[int(f[j]['passed'])-int(b[j]['passed'])for j in b]
            change=sum(differences)/len(differences)
            p[v]={'gain':change,'rescued':differences.count(1),'lost':differences.count(-1),
                'full':sum(r['passed'] for r in f.values()),'bare':sum(r['passed'] for r in b.values())}
            gains[v].append(change)
        if 'old'in p and 'new'in p and groups[x,'old','bare'].keys()==groups[x,'new','bare'].keys():
            p['delta']=p['new']['gain']-p['old']['gain'];both.append(p['delta'])
        per.append(p)
    return {'n':len(ids),'split':split,'template':template,'repeats':repeats,'cells':cells,
            'paired':per,'gains':{v:ci(gains[v])for v in ['old','new']},'delta':ci(both),
            'complete':bool(ids) and len(both)==len(ids)}
def assess(main,hold):
    if not(main['complete'] and hold['complete']):return 'incomplete'
    new=main['gains']['new'];lohi=new['interval']
    if not lohi:return 'insufficient'
    if lohi[0]>.1 and hold['gains']['new']['value']>=0:return 'retain'
    r=main['repeats']; regress=any(p['new']['full']>r/2>=p['new']['bare'] for p in main['paired']+hold['paired'])
    a,b=(main['cells']['new_'+k]for k in ['bare','full'])
    saves=any(a[k]!=None and b[k]!=None and b[k]>a[k]for k in ['input_tokens','elapsed_ms'])
    if lohi[1]<.10 and not regress and saves:return 'simplify_candidate'
    return 'insufficient'
def summary(rows,qs,n=3):
    checked,dups=validate(rows,qs);numbers={}
    for t in sorted(set(r['template']for r in checked)):
        m,h=[matrix(checked,qs,split,t,n)for split in ('main','holdout')]
        numbers[t]={'main':m,'holdout':h,'decision':assess(m,h)}
    return {'format':1,'source':checked[0]['source'],'duplicates':dups,'reports':numbers,'tasks':list(qs.values()),'records':checked}
def prompt_ids(tok,messages,template):
    if template=='native':
        ids=tok.apply_chat_template(messages,add_generation_prompt=True,tokenize=True,enable_thinking=False)
        return list(ids.input_ids if hasattr(ids,'input_ids') else ids)
    text=''.join('<|im_start|>'+m['role']+'\n'+m['content']+'<|im_end|>\n' for m in messages)+'<|im_start|>assistant\n<think>\n\n</think>\n\n'
    return tok.encode(text,add_special_tokens=False)
def run_mlx(pending,qs,skills,folders,out,timeout,input_limit):
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
    import mlx.core as mx
    from mlx_lm import load,stream_generate
    from mlx_lm.sample_utils import make_sampler
    from importlib.metadata import version
    runtime={k:version(k)for k in ('mlx','mlx-lm','transformers','tokenizers')}
    models={}; inputs={}
    for name,folder in folders.items():
        fail(folder.is_dir() and (folder/'model.safetensors').is_file(),'need local single-file MLX snapshots')
        fail(not any((folder/f).exists()for f in ['model.bin','pytorch_model.bin','model.py']),'use only MLX weights and tokenizer files')
        for file in ('config.json','tokenizer_config.json'):
            fail('auto_map' not in parse(read(folder/file)),'no remote code permitted')
        models[name]=load(str(folder.resolve()),tokenizer_config={'trust_remote_code':False})
    for row in pending:
        messages=prompt(qs[row['task_id']],skills[row['arm']])
        ids=prompt_ids(models[row['version']][1],messages,row['template'])
        fail(len(ids)<input_limit,'input limit exceeded; nothing run')
        if row['template']=='shared':
            key=row['task_id'],row['arm']
            fail(inputs.setdefault(key,ids)==ids,'shared inputs differ')
    for i,row in enumerate(pending):
        m,t=models[row['version']]
        ids=prompt_ids(t,prompt(qs[row['task_id']],skills[row['arm']]),row['template'])
        sampler=make_sampler(temp=SETTINGS['temperature'],top_p=SETTINGS['top_p'],top_k=SETTINGS['top_k'])
        mx.random.seed(row['seed'])
        response='';status='ok';tokens=0
        start=time.monotonic()
        gen=stream_generate(m,t,ids,max_tokens=SETTINGS['max_tokens'],sampler=sampler)
        try:
            for step in gen:
                response+=step.text;tokens=step.generation_tokens
                if time.monotonic()-start>timeout:
                    status='timeout';break
                if getattr(step,'finish_reason',None)=='length':status='limit'
        finally:gen.close()
        elapsed=round((time.monotonic()-start)*1000)
        record={**row,'runtime':runtime,'engine':'mlx','source':'local_weights',
                'model_requested':row['snapshot'],'model_returned':None,
                'status':status,'elapsed_ms':elapsed,
                'input_tokens':len(ids),'output_tokens':tokens,'ids_hash':digest(ids),'response':response,
                'fee_micros':0,'currency':'LOCAL','human_actions':0}
        with out.open('a',encoding='utf8')as f:
            f.write(compact(record)+'\n');f.flush();os.fsync(f.fileno())
        if i%24==0 or i==len(pending)-1:print('complete',i+1,len(pending),flush=True)
def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['plan','run','score','demo','fixture'])
    p.add_argument('--tasks',type=Path,default=BASE/'tasks.json')
    p.add_argument('--skill',type=Path,default=BASE/'SKILL.md')
    p.add_argument('--short',type=Path)
    p.add_argument('--snapshot-old',type=Path);p.add_argument('--snapshot-new',type=Path)
    p.add_argument('--template',choices=['native','shared','both'],default='both')
    p.add_argument('--records',type=Path);p.add_argument('--export',type=Path)
    p.add_argument('--max-calls',type=int,default=0,help='zero skips inference')
    p.add_argument('--max-budget',type=float,default=0,help='Local mode only supports 0. Use api.py for compatible services.')
    p.add_argument('--max-input',type=int,default=4096)
    p.add_argument('--timeout',type=float,default=30)
    p.add_argument('--repeat',type=int,default=3)
    a=p.parse_args();frozen=verify();qs=tasks(a.tasks)
    fail(a.max_budget==0,'This entry point is local. Use api.py for budgeted endpoint calls.')
    fail(1<=a.repeat<=20 and 0<a.timeout<=600 and 1<=a.max_input<=32768 and a.max_calls>=0,'invalid limits')
    if a.action in ['score','demo']:
        records=a.records or BASE/'evidence'/'runs.jsonl'
        result=summary(iter_records(records),qs,a.repeat)
        if a.export:
            with a.export.open('x',encoding='utf8')as w:w.write(compact(result)+'\n')
        print(compact({t:{'main':d['main']['delta'],'holdout':d['holdout']['delta'],'decision':d['decision']} for t,d in result['reports'].items()}))
        return
    default=a.skill.resolve()==(BASE/'SKILL.md').resolve()
    skills={'bare':'','full':read(a.skill,64000)}
    fail(bool(skills['full'].strip()),'empty skill')
    if a.short or default:skills['short']=read(a.short or BASE/'short.md',64000)
    fail(not any('<|im_' in s for s in skills.values()),'unexpected template delimiter')
    folders={k:v for k,v in [('old',a.snapshot_old),('new',a.snapshot_new)]if v is not None}
    versions={**frozen['ids']}
    if folders:
        versions={}
        for k,path in folders.items():
            d=sha(path/'model.safetensors');versions[k]=frozen['ids'][k]if d==WEIGHTS[k]else 'local-'+d
            if d==WEIGHTS[k]:fail(sha(path/'tokenizer.json')=='aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4','tokenizer changed')
        fail(len(set(versions.values()))==len(versions),'different snapshots needed')
    combos=plan(qs,skills,versions,['native','shared'] if a.template=='both'else[a.template],(DEFAULT_SEEDS+tuple(range(1000,1017)))[:a.repeat])
    store=a.records
    existing=[]
    if store and store.exists():
        existing,_=validate(iter_records(store),qs)
        fail(set(r['run_id']for r in existing)<={r['run_id'] for r in combos},'unrelated records; start a new file')
    done={r['run_id']for r in existing}
    jobs=[z for z in combos if z['run_id']not in done]
    print(compact(dict(planned=len(combos),left=len(jobs),this_run=min(a.max_calls,len(jobs)),decode_ceiling=min(a.max_calls,len(jobs))*SETTINGS['max_tokens'],external_api_fee=0)),flush=True)
    if a.action=='plan':return
    fail(store is not None,'choose an output JSONL with --records')
    if a.action=='fixture':
        fail(not existing and not store.exists(),'fixture needs a new path')
        with store.open('x',encoding='utf8')as f:
            for j,i in enumerate(combos):
                q=qs[i['task_id']]
                x={'answer':q['answer']if j%3 else []}
                f.write(compact({**i,'engine':'fixture','source':'fixture','status':'ok','response':compact(x),'elapsed_ms':1,'human_actions':0})+'\n')
        return
    fail(bool(folders),'provide at least one local snapshot')
    fail(a.max_calls>0,'set --max-calls after reviewing plan')
    fail(not store.is_symlink() and store.resolve()!=(BASE/'evidence/runs.jsonl').resolve(),'choose a fresh local output file')
    lock=store.with_suffix(store.suffix+'.lock')
    with lock.open('x')as h:h.write(str(os.getpid()))
    try:
        if jobs:run_mlx(jobs[:a.max_calls],qs,skills,folders,store,a.timeout,a.max_input)
    finally:lock.unlink(missing_ok=True)
if __name__=='__main__':
    try:cli()
    except (ValueError,OSError,KeyError,TypeError,ImportError)as e:sys.exit(str(e))
