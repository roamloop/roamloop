"""Widen only the search slate. The fixed queries and original trial scores stay intact."""
from __future__ import annotations
import argparse, contextlib, json, os, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from score_routes import (ORDERS, RECORDS, KEYS, check_inputs, dense, dump, evaluate, from_json,
                          grade, read_journals, read_one, require, sha, summarize, tasks)
from local_routes import turns
from local_routes import discover
from frontier import FORMAT, load, parse

@contextlib.contextmanager
def wider(tools,python):
    # Use the frozen worker's own code, with only the explicit BM25 limit changed.
    # Preserve default_limit=3 in the tool's published signature and request more at call time.
    import tempfile
    text=(HERE/'code_layer.py').read_text()
    for old,new in (("'limit':3","'limit':10"),('len(hits)>3','len(hits)>10')):
        require(text.count(old)==1, 'CodeMode source changed')
        text=text.replace(old,new)
    with tempfile.TemporaryDirectory() as td:
        script=Path(td)/'ten.py'
        script.write_text(text)
        worker=subprocess.Popen([str(python.absolute()),'-IB',str(script)],stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,text=True,encoding='utf8',
                    env={'LANG':'en_US.UTF-8','PATH':os.defpath,'DO_NOT_TRACK':'1','FASTMCP_SHOW_CLI_BANNER':'false'})
        def rpc(arg):
            worker.stdin.write(dense(arg)+'\n')
            worker.stdin.flush()
            return from_json(worker.stdout.readline())
        try:
            meta=rpc({'items':tools})
            yield meta,rpc
        finally:
            worker.stdin.close()
            require(worker.wait(timeout=30)==0,'Worker failed')

def rerun(a):
    from local_model import Greedy
    meta,cm,logs=read_journals(RECORDS/'responses')
    views=load(a.capture)
    require(meta['views']==sha(dense(views).encode()),'View mismatch')
    model=Greedy(a.weights)
    require(all(meta.get(k)==v for k,v in model.spec.items()), 'Different model configuration')
    a.out.mkdir(parents=True,exist_ok=True)
    for order in ORDERS:
        model.reset()
        index,variants=turns(order,views)
        docs=variants['full']
        by_name={t['name']:t for t in docs}
        key='search-'+order
        path=a.out/(key+'.jsonl')
        spec={'source':'local_weights','same_queries_as':sha((RECORDS/'responses'/(key+'.jsonl')).read_bytes()),
              'source_hash':sha(Path(__file__).read_bytes()),'limit':10,'order':order,
              'model_requested':meta['model_requested'],'views':meta['views']}
        if not path.exists():
            with path.open('x')as fp:fp.write(dense(spec)+'\n')
        first,*cache=map(from_json,path.read_bytes().splitlines())
        require(first==spec,'Use a new output folder')
        with wider(docs,a.code_python) as (info,request), path.open('a') as fp:
            require(info['runtime']==cm['code_mode'] and sha(dense(info['meta']).encode())==cm['meta_digest'],
                    'Different search declarations')
            banner=discover(index,info['meta'],'search').replace('up to three','up to ten')
            for i,((case,lang,prompt),orig) in enumerate(zip(tasks(),logs[key])):
                if i<len(cache):
                    require((case,lang)==(cache[i]['case'],cache[i]['lang']),'Wrong order')
                    continue
                query=read_one(orig['steps'][0],'query')
                slate=request({'query':query})['names'] if query else []
                require(slate[:3]==orig['slate'],'Existing slate is not a prefix')
                if len(slate)<=3:
                    row={'case':case,'lang':lang,'reuse':True}
                else:
                    feed=[{'role':'system','content':banner},{'role':'user','content':prompt},
                          {'role':'assistant','content':orig['steps'][0]['response']},
                          {'role':'user','content':'Choose only from these results. '+FORMAT+'\n'+dense([by_name[n] for n in slate])}]
                    step=model.chat(feed,144)
                    obj=parse(step['response']) if step['status']=='ok' else None
                    ok=bool(obj and obj['name']in slate and request({'record':obj})['recorded'])
                    row={'case':case,'lang':lang,'reuse':False,'slate':slate,'selection':step,'recorded':ok}
                fp.write(dense(row)+'\n')
                fp.flush()
                os.fsync(fp.fileno())
                if i%8==7:print(order,i+1,flush=True)

def expand(folder,meta,logs):
    new={}
    for order in ORDERS:
        key='search-'+order
        first,*steps=map(from_json,(folder/(key+'.jsonl')).read_bytes().splitlines())
        require(first=={'source':'local_weights','same_queries_as':sha((RECORDS/'responses'/(key+'.jsonl')).read_bytes()),
              'source_hash':sha(Path(__file__).read_bytes()),'limit':10,'order':order,
              'model_requested':meta['model_requested'],'views':meta['views']},'Stale breadth study')
        require([(x['case'],x['lang'])for x in steps]==KEYS, 'Missing task')
        new[key]=[]
        for extra,orig in zip(steps,logs[key]):
            if extra['reuse']:
                new[key].append(orig)
            else:
                slate=extra['slate']
                require(slate[:3]==orig['slate'] and 3<len(slate)<=10 and len(slate)==len(set(slate)),
                        'Unexpected slate')
                new[key].append({**orig,'steps':[orig['steps'][0],extra['selection']],
                                'slate':slate,'recorded':extra['recorded']})
    return new

def score(folder,capture=None):
    from score_routes import compare
    meta,cm,logs=read_journals(RECORDS/'responses')
    old=from_json((RECORDS/'input_checks.json').read_bytes())
    _,byarm=evaluate(meta,cm,logs,old)
    new=expand(folder,meta,logs)
    ref=check_inputs(capture,new) if capture else from_json((folder/'checks.json').read_bytes())
    require(ref['views']==meta['views'] and old['defaults']==ref['defaults'] and old['names']==ref['names'],
            'Wrong catalog')
    rows=[grade('search',o,r,ref)for o in ORDERS for r in new['search-'+o]]
    total=summarize(rows)
    total.pop('reused')
    result={'selection_repeats':sum(len(r['slate'])>3 for seq in new.values() for r in seq),
            'totals':total,'change':compare(byarm['search'],rows),
            'journals':{k:sha((folder/(k+'.jsonl')).read_bytes())for k in new}}
    if capture and not (folder/'scores.json').exists():
        require(folder.resolve()!=(RECORDS/'breadth').resolve(),'Do not edit the reference results')
        for name,value in (('checks',ref),('scores',result)):
            with (folder/(name+'.json')).open('x') as f:f.write(dump(value))
    else:
        require(ref==from_json((folder/'checks.json').read_bytes()) and
                result==from_json((folder/'scores.json').read_bytes()),'Result changed')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=RECORDS/'breadth')
    p.add_argument('--capture',type=Path)
    p.add_argument('--weights',type=Path)
    p.add_argument('--code-python',type=Path)
    a=p.parse_args()
    if a.weights:
        require(a.code_python and a.capture and a.out.resolve()!=(RECORDS/'breadth').resolve(),
                'Choose a new folder and give --code-python and --capture')
        rerun(a)
    r=score(a.out,a.capture)
    print(dump(r['totals']))
    print('Gained',len(r['change']['gain']),'lost',len(r['change']['loss']))
