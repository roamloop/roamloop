"""A paired experiment from capability search to the delivered file."""
from __future__ import annotations
import argparse,sys,json,hashlib,time,random,subprocess,itertools,os
from pathlib import Path
from workbench import ROOT,OP,docs,valid,execute,contract,VERSION
from requests_bank import banks,verify
sys.path.insert(0,str(ROOT.parents[1]/'shared'))
import experiments
from model_port import pack,key,check
SYSTEM='你负责根据一句请求调用工具。所有字段都必填，严格按约定类型填写。只给一个 JSON 对象 {"tool":"工具名","args":{"参数名":值}}。接口不能满足要求、需要补充必要信息或权限不符，返回 {"tool":null,"args":{}}。只允许列表内的工具，不加解释。'
FLAVOURS=('mcp','openapi','cli')
def pairs(seq):
    check(len(seq)==len(dict(seq)),'duplicate key')
    return dict(seq)
def parse(s):
    def bad(_):raise ValueError('nonfinite')
    return json.loads(s,object_pairs_hook=pairs,parse_constant=bad)
def read(path,limit=32*1024*1024):
    check(path.is_file()and path.stat().st_size<=limit,'expected a small JSON file')
    return path.read_text('utf-8-sig')
def retrieve(data):
    prepared=subprocess.run(['node',str(ROOT/'search.cjs')],input=pack(dict(docs=docs(),queries=data)).encode(),
                            timeout=20,check=True,capture_output=True)
    return parse(prepared.stdout)
def signature(t):
    f=t['inputSchema']['properties']
    fields={k:'|'.join(v['enum']) if 'enum'in v else 'integer('+str(v['minimum'])+'..'+str(v['maximum'])+')'for k,v in f.items()}
    return [t['name'],t['description'],fields,t['offline'],t['read_only']]
def prepare(cases=None):
    rows=banks() if cases is None else cases
    root=retrieve(rows)
    cat={r['name']:r for r in root['catalog']}
    all_names=list(cat)
    check(len(cat)==len(OP)==24 and set(cat)==set(OP),'catalog drift')
    plans=[];cases={q['id']:q for q in rows}
    for q in rows:
        i=q['id'];patch=q['change'];name=patch['name']
        change=cat[name]['description']
        check(change.count(patch['old'])==1,'source description absent')
        before={n:signature(r) for n,r in cat.items()};after={**before,name:before[name][:]}
        after[name][1]=change.replace(patch['old'],patch['new'])
        rng=random.Random(int(key(i)[:6],16));base=rng.sample(all_names,len(all_names))
        for route,order in itertools.product(['all','search'],[1,2]):
            position=base if order==1 else list(reversed(base))
            for arm,options in [('before',before),('after',after)]:
                ranked=root['found'][i][arm]
                selected=position if route=='all' else [n for n in position if n in ranked]
                # Preserve alternate orders even when only one candidate changes.
                label='choose-v1-'+i+'-'+route+'-'+str(order)+'-'+arm
                prompt=q['ask']+'\n每项为[工具名,说明,参数值范围（竖线分隔可选字符串）,离线可用,只读]。\n'+pack([options[n]for n in selected])
                meta=dict(id=i,order=order,arm=arm,route=route,candidates=selected,ranked=ranked,task_hash=key(q))
                plans.append(dict(label=label,meta=meta,limit=96,seed=2183,
                    messages=[dict(role='system',content=SYSTEM),dict(role='user',content=prompt)]))
    random.Random(713025).shuffle(plans)
    return rows,root['catalog'],plans
def evaluate(q,meta,response,status='ok'):
    allowed=q['allow'];names=meta['candidates']
    discover=any(i in names for i in allowed)if allowed else None
    valid_format=False
    tool='格式错误';a=None
    try:
        parsed=parse(response)
        if (status=='ok'and type(parsed)==dict and set(parsed)=={'tool','args'}and
            (type(parsed['tool'])==str or parsed['tool']is None) and type(parsed['args'])==dict):
            tool=parsed['tool'];a=parsed['args'];valid_format=True
    except (ValueError,TypeError,RecursionError):pass
    chosen=valid_format and (tool in allowed and tool in names if allowed else tool is None and a=={})
    structure=invoked=None;file=None
    reason='';passed=False
    if not valid_format:reason='未按调用格式返回' if status=='ok' else '没有完成输出'
    elif tool is None:
        passed=chosen
        if not passed:reason='没有给出调用'if discover!=False else'检索未找到所需工具'
    elif tool not in names:reason='不在所给目录中'
    else:
        structure=valid(tool,a)
        if structure:
            try:file=execute(tool,a);invoked=True
            except ValueError:invoked=False
            passed=bool(chosen and invoked and file==q['expected'])
        if not allowed:reason='没有合适工具，却发起了调用'
        elif not discover:reason='检索未找到所需工具'
        elif not chosen:reason='选错工具'
        elif not structure:reason='参数不合约定'
        elif not invoked:reason='不满足执行条件'
        elif not file:reason='结果为空'
        elif not passed:reason='交付内容不符'
    return dict(candidates=names,ranked=meta['ranked'],choice=tool,args=a,raw=response,
        stages=dict(discover=discover,choose=chosen,arguments=structure,invoke=invoked,deliver=passed),
        reason=reason,output=file)
def base_answer(q,j):
    # Negative control. A top result is used without semantic judgment. Only reference values are supplied.
    names=j['meta']['ranked']
    n=names[0] if names else None
    return pack(dict(tool=n,args={k:q['example'][k]for k in OP[n][4]if k in q['example']} if n else {}))
def paired(cases,jobs,records=None):
    lookup={q['id']:q for q in cases};pairs_map={}
    if records is None:
        jobs=[j for j in jobs if j['meta']['route']=='search'and j['meta']['order']==1]
    else:
        check(len(records)==len(jobs)and len({(r['source'],r['model_requested'],r.get('model_returned'),r['manifest'])for r in records})==1,'incomplete or mixed snapshots')
        byid={r['label']:r for r in records}
        check(len(byid)==len(records),'duplicate row')
    for j in jobs:
        meta=j['meta'];i=meta['id'];q=lookup[i]
        entry={k:meta[k]for k in ('id','route','order')}
        slot=pairs_map.setdefault(tuple(entry.values()),entry)
        if records is None:
            t=evaluate(q,meta,base_answer(q,j))
            t.update(elapsed_ms=None,input_tokens=None,output_tokens=None)
        else:
            r=byid[j['label']]
            check(key(j)==r['job_hash'] and meta==r['meta'],'unmatched trial')
            t=evaluate(q,meta,r['response'],r['status'])
            t.update({k:r.get(k) for k in ['elapsed_ms','input_tokens','output_tokens','fee_micros','currency','identity_status']})
        slot[meta['arm']]=t
    return sorted(pairs_map.values(),key=lambda r:(list(lookup).index(r['id']),r['route'],r['order']))
def render(prepared,journal=None):
    cases,catalog,jobs=prepared
    controls=paired(cases,jobs)
    sources=[dict(id='baseline',kind='local_tool',name='目录首选 · 参考参数',model=None,rows=controls)]
    if journal:
        res=load_log(journal)
        trial=paired(cases,jobs,res);z=res[0];src=z['source']
        check(src in ('local_weights','local_server','official','third_party_compatible'),'source missing')
        check(src=='local_weights'or all(r['identity_status']=='reported'for r in res),'returned model IDs absent or conflicting')
        sources.append(dict(id='trial',kind=src,name='Qwen3 4B' if src=='local_weights' and '/Qwen3-4B-'in z['model_requested'] else z.get('model_returned')or z['model_requested'],
            model=z.get('model_returned') or z['model_requested'],requested=z['model_requested'],identity_status=z['identity_status'],rows=trial))
    return dict(schema=1,catalog=catalog,cases=cases,sources=sources)
def load_log(path):
    return [parse(s)for s in read(path).splitlines()if s.strip()]
def site(data):
    return 'window.A07 = '+pack(data).replace('<',r'\u003c').replace('\u2028',r'\u2028').replace('\u2029',r'\u2029')+';\n'
def with_patch(case,f):
    ops=parse(read(f,65536));t=case['change']
    check(type(ops)==list and len(ops)==2,'expected a JSON Patch with one test and one replace')
    check(ops[0]==dict(op='test',path=t['path'],value=t['old']),'test the exact previous value and path')
    repl=ops[1]
    check(type(repl)==dict and set(repl)=={'op','path','value'} and repl['path']==t['path'] and repl['op']=='replace'
          and type(repl['value'])==str and 0<len(repl['value'].strip())<=512 and not any(ord(z)<32 for z in repl['value']),'expect one description replacement')
    return {**case,'change':{**t,'new':repl['value']}}
def cli():
    p=argparse.ArgumentParser(description=__doc__);experiments.args(p)
    p.add_argument('--case');p.add_argument('--patch',type=Path)
    p.add_argument('--replay',type=Path);p.add_argument('--site',type=Path)
    opt=p.parse_args()
    check(not opt.patch or opt.case,'--patch needs --case')
    data=verify()
    if opt.case:
        sub=[q for q in data if q['id']==opt.case]
        check(len(sub)==1,'unknown case')
        data=[with_patch(sub[0],opt.patch)] if opt.patch else sub
    prep=prepare(data)
    if opt.replay or opt.site or (opt.case and not opt.max_calls):
        check(not opt.max_calls and not opt.live,'replay does not make calls')
        report=render(prep,opt.replay)
        if opt.site:
            with opt.site.open('x',encoding='utf8')as f:f.write(site(report))
        else:print(pack(report['sources'][-1]['rows']))
    else:experiments.record(prep[2],opt)
if __name__=='__main__':
    try:cli()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError)as e:sys.exit(str(e))
