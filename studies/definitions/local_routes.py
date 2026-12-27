"""Five paired presentations. Local inference only. One append-only journal per arm/order."""
from __future__ import annotations
import argparse, json, os, sys, subprocess, contextlib, shutil
from pathlib import Path
DIR=Path(__file__).resolve().parent
sys.path.insert(0,str(DIR))
from frontier import CASES,load,messages,parse,sha,dense,FORMAT,pairs
ARMS=['full','trim','index','search','both']

def turns(order,views):
    index=views['index']
    if order=='reverse':index={k:v[::-1] for k,v in reversed(list(index.items()))}
    return index,{k:v[::(-1 if order=='reverse' else 1)] for k,v in views.items() if k!='index'}

def tasks():
    for case,en,zh,name,goal in CASES:
        for lang,prompt in [('en',en),('zh',zh)]:yield case,lang,prompt

def read_one(first,key):
    try:
        d=json.loads(first['response'],object_pairs_hook=pairs)
        if (first['status']=='ok' and isinstance(d,dict) and set(d)=={key}
            and isinstance(d[key],str) and 0<len(d[key].strip())<=180
            and all(ord(c)>=32 for c in d[key])):
            return d[key].strip()
    except (ValueError,TypeError,RecursionError):pass
    return None

def discover(index,meta,arm):
    desc='Choose the most suitable tool name for the task. Reply only with {"name":"exact_tool_name"}. You will see its input schema next.\n'
    if arm=='index':return desc+dense(index)
    text='Discover a tool for this task with one search. Reply only with {"query":"short English search terms"}. Use exact identifiers if known. Full details of up to three candidates follow.\n'+dense(meta)
    return text+('\n'+dense(index) if arm=='both' else '')

@contextlib.contextmanager
def codemode(arm,tools,python):
    if arm not in ('search','both'):
        yield None
        return
    if not python:raise ValueError('Provide an isolated FastMCP environment using --code-python.')
    proc=subprocess.Popen([str(python.absolute()),'-I','-B',str(DIR/'code_layer.py')],stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,text=True,encoding='utf8',env={'PATH':os.defpath,'LANG':'en_US.UTF-8','FASTMCP_SHOW_CLI_BANNER':'false','DO_NOT_TRACK':'1'})
    def request(packet):
        proc.stdin.write(dense(packet)+'\n')
        proc.stdin.flush()
        out=json.loads(proc.stdout.readline())
        if 'error' in out:raise RuntimeError('CodeMode did not complete.')
        return out
    try:
        info=request({'items':tools})
        yield (info,request)
    finally:
        proc.stdin.close()
        if proc.wait(timeout=30)!=0:raise RuntimeError('Check the CodeMode runner.')

def route(arm,task,index,docs,code,model):
    table={t['name']:t for t in docs}
    steps=[]
    def ask(msg,limit):
        res=model.chat(msg,limit)
        steps.append(res)
        return res
    slate=list(table)
    if arm in ('full','trim'):
        inputs=messages(docs,task)
    else:
        banner=discover(index,code[0]['meta'] if code else None,arm)
        prompt=[{'role':'system','content':banner},{'role':'user','content':task}]
        first=ask(prompt,72)
        key='name' if arm=='index' else 'query'
        intent=read_one(first,key)
        if arm=='index':
            slate=[intent] if intent in table else []
        else:
            slate=code[1]({'query':intent})['names'] if intent else []
        if not slate:return {'steps':steps,'slate':[],'recorded':False}
        if not all(n in table for n in slate):raise RuntimeError('Search returned an unexpected name')
        # Preserve the first-turn text. Standardize only the display of full candidate contracts.
        inputs=prompt+[{'role':'assistant','content':first['response']},
            {'role':'user','content':'Choose only from these results. '+FORMAT+'\n'+dense([table[n] for n in slate])}]
    reply=ask(inputs,144)
    parsed=parse(reply['response']) if reply['status']=='ok' else None
    recorded=bool(parsed and parsed['name'] in slate)
    if recorded and code:
        recorded=code[1]({'record':parsed})['recorded']
    return {'steps':steps,'slate':None if arm in ('full','trim') else slate,'recorded':recorded}

def run(a):
    from local_model import Greedy
    views=load(a.capture)
    model=Greedy(a.weights,True)
    if shutil.disk_usage('.').free<6*1024**3:raise RuntimeError('Disk headroom')
    a.output.mkdir(parents=True,exist_ok=True,mode=0o700)
    for arm in a.arms:
        for order in a.orders:
            model.reset()
            index,variants=turns(order,views)
            docs=variants['trim' if arm=='trim' else 'full']
            file=a.output/f'{arm}-{order}.jsonl'
            spec={**model.spec,'arm':arm,'order':order,'views':sha(dense(views).encode()),
                'cases':sha((DIR/'cases.json').read_bytes()),'generation_source':sha((DIR/'local_model.py').read_bytes()),
                'route_source':sha(Path(__file__).read_bytes()),'frontier_source':sha((DIR/'frontier.py').read_bytes())}
            with codemode(arm,docs,a.code_python) as code:
                if code:
                    spec.update({'code_mode':code[0]['runtime'],'meta_digest':sha(dense(code[0]['meta']).encode()),
                      'transform_source':sha((DIR/'code_layer.py').read_bytes())})
                lines=[json.loads(s) for s in file.read_bytes().splitlines()] if file.exists() else []
                if lines and lines[0]!=spec:raise RuntimeError('Journal does not match the frozen experiment.')
                if not lines:
                    with file.open('x',encoding='utf8')as f:f.write(dense(spec)+'\n')
                with file.open('a',encoding='utf8')as f:
                    for i,(key,lang,prompt) in enumerate(tasks(),1):
                        if i<len(lines):
                            if (key,lang)!=(lines[i]['case'],lines[i]['lang']):raise RuntimeError('Incorrect trial order.')
                            continue
                        row=route(arm,prompt,index,docs,code,model)
                        f.write(dense({'case':key,'lang':lang,**row})+'\n')
                        f.flush();os.fsync(f.fileno())
                        if i%6==0 or i==1:print(arm,order,i,'turns',len(row['steps']),'MiB',model.mx.get_active_memory()>>20,flush=True)
                        if a.stop_after and i>=a.stop_after:break
            print(arm,order,'done',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('capture','weights','output'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--code-python',type=Path)
    p.add_argument('--arms',choices=ARMS,nargs='+',default=ARMS)
    p.add_argument('--orders',choices=['forward','reverse'],nargs='+',default=['forward','reverse'])
    p.add_argument('--stop-after',type=int)
    run(p.parse_args())
