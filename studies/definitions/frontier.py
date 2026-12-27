"""Three small, fixed panels per case for budgeted A07 retests. No live tool transport."""
from __future__ import annotations
import hashlib, json, subprocess
from collections import defaultdict
from pathlib import Path
HERE=Path(__file__).resolve().parent
CASENAME='cases.json'
SOURCES=HERE/'records/sources.json'
CASES=json.loads((HERE/CASENAME).read_text('utf8'))
TASKS={k:(en,zh,name,goal) for k,en,zh,name,goal in CASES}
FORMAT='Return one JSON object {"name":"exact_tool_name","arguments":{...}}. Include only requested options and mandatory parameters. No markdown or explanations.'
def dense(data):
    return json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def sha(blob):return hashlib.sha256(blob).hexdigest()
def capture_files(folder):
    folder=Path(folder).resolve(strict=True)
    if not folder.is_dir():raise ValueError('Use the study capture directory.')
    out={}
    for src in json.loads(SOURCES.read_bytes()):
        path=folder/(src['key']+'.json')
        if (path.is_symlink() or not path.is_file() or path.stat().st_size!=src['bytes']
             or sha(path.read_bytes())!=src['sha256']):
            raise ValueError('The capture differs from its pinned release. Do not submit it.')
        out[src['key']]=path
    return out
def load(folder):
    capture_files(folder)
    data=subprocess.run(['node',str(HERE/'tables.cjs'),'views',str(Path(folder).resolve())],
                        check=True,timeout=40,capture_output=True).stdout
    return json.loads(data)
def pairs(pairs):
    out=dict(pairs)
    if len(out)!=len(pairs):raise ValueError('Duplicate input')
    return out
def parse(raw):
    try:
        if not isinstance(raw,str) or len(raw)>16384:return None
        ans=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError()))
        if (isinstance(ans,dict) and set(ans)=={'name','arguments'}
                and isinstance(ans['name'],str) and isinstance(ans['arguments'],dict)):
            dense(ans)
            return ans
    except (ValueError,TypeError,RecursionError):pass
    return None
def defaults(schema):
    return {k:s['default'] for k,s in schema.get('properties',{}).items()
            if 'default' in s and k not in schema.get('required',[])}
def normalize(x):
    # Only the order of these two filter arrays is immaterial in our tasks.
    return {k:sorted(v) if k in ('types','names') and isinstance(v,list) and all(isinstance(i,str) for i in v)
            else v for k,v in x.items()}
def same(a,b):
    if isinstance(a,dict) and isinstance(b,dict):
        return set(a)==set(b) and all(same(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):
        return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    return (type(a)==type(b) or {type(a),type(b)}<={float,int}) and a==b
def matches(result,name,goal,opts):
    if not result or result['name']!=name:return False
    values=result['arguments']
    if not set(goal)<=set(values):return False
    return same(normalize({**opts,**values}),normalize({**opts,**goal}))
def messages(items,task):
    return [{'role':'system','content':'Choose one tool from this catalog for the user. '+FORMAT+'\n'+dense(items)},
            {'role':'user','content':task}]
def panels(source):
    names=[r[3] for r in CASES]
    for i,row in enumerate(CASES):
        group=names[(i//4)*4:(i//4)*4+4]
        for n in [names[1],names[3],names[11],names[18]]:
            if n not in group and len(group)<6:group.append(n)
        yield row,group
def jobs(capture):
    views=load(capture)
    maps={k:{t['name']:t for t in views[k]} for k in ('full','trim')}
    requests=[]
    for (case,en,zh,name,answer),panel in panels(views):
        defs=defaults(maps['full'][name]['inputSchema'])
        for lang,task in [('en',en),('zh',zh)]:
            for method in ('full','trim','names'):
                items=[maps[method][k] for k in panel] if method!='names' else panel
                requests.append({'label':f'six/{case}/{lang}/{method}','seed':int(case[1:])*23,'limit':144,
                 'messages':messages(items,task),
                 'meta':{'case':case,'lang':lang,'arm':method,'defaults':defs,'target':name,'required':answer}})
    return requests
def score(rows):
    totals=defaultdict(lambda: {'n':0,'strict_json':0,'selected':0,'task_match':0})
    for r in rows:
        m=r['meta']
        answer=parse(r['response']) if r.get('status')=='ok' else None
        t=totals[m['arm']]
        t['n']+=1
        t['strict_json']+=int(bool(answer))
        t['selected']+=int(bool(answer) and answer['name']==m['target'])
        t['task_match']+=int(matches(answer,m['target'],m['required'],m['defaults']))
    return {'scope':'six fixed candidates, no upstream execution','arms':dict(totals)}
