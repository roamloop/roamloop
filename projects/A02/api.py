"""Optional compatible endpoint replay. No network unless the caller explicitly adds --live."""
from pathlib import Path
import argparse,json,os,sys
import main as m
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parents[1]/'shared'))
import experiments,model_port
def build(qs,skills,model,n=3):
    versions={'new':model_port.model_id(model)}
    seeds=m.DEFAULT_SEEDS[:n]
    plan=m.plan(qs,skills,versions,['native'],seeds)
    return [{'label':'text-skill-'+z['run_id'],'seed':z['seed'],'limit':m.SETTINGS['max_tokens'],
             'meta':z,'messages':m.prompt(qs[z['task_id']],skills[z['arm']])}for z in plan]
def convert(rows,version,jobs):
    lookup={j['label']:j for j in jobs}
    out=[]
    for r in rows:
        m.fail(r.get('source')in ('official','third_party_compatible','local_server'),'use main.py for local weights')
        j=lookup[r['label']]
        m.fail(model_port.key(j)==r['job_hash'] and r['model_requested']==j['meta']['snapshot'],'job changed')
        m.fail(r['identity_status']=='reported' and r.get('model_returned'),'provider did not unambiguously identify a model; check private journal')
        meta={**j['meta'],'version':version,'snapshot':r['model_returned']}
        setting={k:v for k,v in r['settings'].items()if k!='seed'}
        z={**meta,**{k:r[k]for k in ('source','endpoint_ref','model_requested','model_returned','model_body','model_header','response','elapsed_ms','input_tokens','output_tokens','currency','fee_micros','ceiling_micros','status','cache_hit')},
           'settings':{**setting,'seed_sent':'seed'in r['settings']},'engine':'chat-completions',
           'run_id':m.digest([version,r['request_ref']])[:32],'human_actions':0}
        if z['status']=='other':z['status']='rejected'
        out.append(z)
    return out
def merge(left,right,qs):
    combined=left+right
    m.fail(len({(r['source'],r['endpoint_ref'])for r in combined})==1,'keep endpoint families separate')
    m.validate(combined,qs)
    return combined
def main():
    p=argparse.ArgumentParser(description=__doc__)
    experiments.args(p)
    p.add_argument('--tasks',type=Path,default=base/'tasks.json')
    p.add_argument('--skill',type=Path,default=base/'SKILL.md')
    p.add_argument('--short',type=Path)
    p.add_argument('--new',type=Path,help='Convert a finished, private compatible journal to A02 JSONL.')
    p.add_argument('--old',type=Path,help='Optional second journal from same endpoint.')
    p.add_argument('--export',type=Path)
    a=p.parse_args()
    m.fail(not a.local_weights,'use main.py run for local weights')
    qs=m.tasks(a.tasks)
    skills={'bare':'','full':m.read(a.skill,64000)}
    m.fail(bool(skills['full'].strip()),'empty skill')
    if a.short or a.skill.resolve()==(base/'SKILL.md').resolve():skills['short']=m.read(a.short or base/'short.md',64000)
    if a.new or a.old:
        m.fail(a.new and a.export and not a.live,'need --new and --export without --live')
        def source(path,v):
            rows=list(m.iter_records(path));m.fail(bool(rows),'empty journal')
            return convert(rows,v,build(qs,skills,rows[0]['model_requested']))
        result=merge(source(a.old,'old') if a.old else [],source(a.new,'new'),qs)
        with a.export.open('x',encoding='utf8')as f:
            for z in result:f.write(m.compact(z)+'\n')
        return
    model=os.getenv('MODEL')if a.max_calls else 'preview'
    experiments.record(build(qs,skills,model),a)
if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,KeyError)as e:sys.exit(str(e))
