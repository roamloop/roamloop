"""An additional paired study with original JSON Schema fields. Same names, order, task and seed."""
import diagnose as d
import copy,sys
from workbench import contract
def prepare():
    cases,catalog,jobs=d.prepare()
    by_id={q['id']:q for q in cases};source={x['name']:x for x in catalog}
    for j in jobs:
        m=j['meta'];q=by_id[m['id']];patch=q['change']
        tools=[]
        for name in m['candidates']:
            t=source[name];desc=t['description']
            if m['arm']=='after'and name==patch['name']:desc=desc.replace(patch['old'],patch['new'])
            tools.append(dict(name=name,description=desc,inputSchema=t['inputSchema'],offline=t['offline'],read_only=t['read_only']))
        j['messages'][1]['content']=q['ask']+'\n'+d.pack(tools)
        j['label']='schema-'+j['label']
    return cases,catalog,jobs
def report(first,second):
    original=d.render(d.prepare(),first)
    extra=d.render(prepare(),second)
    d.check(original['catalog']==extra['catalog']and original['cases']==extra['cases'],'different catalogs')
    a=original['sources'][1];b=extra['sources'][1]
    d.check(a['kind']==b['kind'] and a['model']==b['model'] and a['requested']==b['requested'],'separate non-identical models')
    a['name']=a['name']+' · 参数简写'
    b['name']=b['name']+' · 完整参数表'
    b['id']='schema'
    original['sources'].append(b)
    return original
if __name__=='__main__':
    p=d.argparse.ArgumentParser(description=__doc__);d.experiments.args(p)
    p.add_argument('--compact',type=d.Path);p.add_argument('--schema',type=d.Path);p.add_argument('--site',type=d.Path)
    opt=p.parse_args();d.verify()
    if opt.site or opt.compact or opt.schema:
        d.check(opt.site and opt.compact and opt.schema and not opt.live and not opt.max_calls,'provide both logs and a fresh output')
        with opt.site.open('x',encoding='utf8')as f:f.write(d.site(report(opt.compact,opt.schema)))
    else:d.experiments.record(prepare()[-1],opt)
