"""Portable evidence envelopes. Raw inputs, credentials and funding never enter a capability rank."""
from __future__ import annotations
import json,hashlib,re
from datetime import datetime
from pathlib import Path,PurePosixPath

SCHEMA='task-evidence/1.0'
STAGES=('discover','choose','arguments','invoke','deliver','reuse')
SOURCES=('local_tool','local_weights','third_party_compatible','local_server','official','simulation','fixture','human')
def compact(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def hash_obj(x):return hashlib.sha256(compact(x).encode()).hexdigest()
def need(x,t):
    if not x:raise ValueError(t)
def artifact(path):
    p=PurePosixPath(path)
    need(not p.is_absolute() and '..'not in p.parts and not any(s in path for s in ('\\',':','?','#','%')) and path and p.parts and p.parts[0]not in ('.ops','.git','private'),'artifact must be a relative export path')
    return path
def validate(x):
    need(type(x)==dict and x.get('schema')==SCHEMA,'schema')
    required={'schema','run_id','task_id','attempt','component','provider','version','family','input_hash','constraints',
              'source','model_requested','model_returned','started_at','duration_ms','stages','accepted','charge','evidence'}
    need(set(x)==required,'field set')
    for k in ('run_id','task_id','component','provider','version','family'):
        need(type(x[k])==str and 0<len(x[k])<=170 and '\n'not in x[k],k)
    need(x['source'] in SOURCES,'source')
    for k in ('model_requested','model_returned'):
        need(x[k]is None or type(x[k])==str and x[k],k)
    if x['source'] in ('official','third_party_compatible','local_server','local_weights'):need(x['model_requested'],'missing model')
    if x['source']=='local_weights':need(x['model_returned'] is None,'local runs have no provider')
    if x['source'] not in ('official','third_party_compatible','local_server','local_weights'):
        need(x['model_requested'] is None and x['model_returned']is None,'unexpected model')
    need(type(x['attempt'])==int and x['attempt']>=1,'attempt')
    need(bool(re.fullmatch('[0-9a-f]{64}',x['input_hash'])),'input digest')
    need(type(x['constraints'])==dict,'constraints')
    need(datetime.fromisoformat(x['started_at'].replace('Z','+00:00')).utcoffset()!=None,'timestamp needs offset')
    need(x['duration_ms'] is None or type(x['duration_ms'])==int and x['duration_ms']>=0,'duration')
    need(type(x['stages'])==dict and set(x['stages'])==set(STAGES),'stage names')
    need(all(t is None or type(t)==bool for t in x['stages'].values()),'stage values')
    need(x['accepted'] is x['stages']['deliver'],'require independent outcome')
    charge=x['charge']
    need(type(charge)==dict and set(charge)=={'micros','currency','basis'},'charge')
    need(charge['currency'] in ('LOCAL','CNY','USD','EUR') and charge['basis'] in ('invoice','estimate','external_zero','virtual','unknown'),'cost basis')
    need((charge['basis']=='unknown')==(charge['micros']is None),'unknown fee convention')
    need(charge['micros']is None or type(charge['micros'])==int and abs(charge['micros'])<10**15,'micros')
    if charge['basis']=='external_zero':need(charge['micros']==0,'expected zero')
    need(type(x['evidence'])==list and x['evidence'],'missing evidence')
    for p in x['evidence']:artifact(p)
    compact(x)
    return x
def make(*,task_id,component,provider,version,family,input_hash,constraints,source,started_at,duration_ms,stages,evidence,
         attempt=1,model_requested=None,model_returned=None,charge=None,run_id=None):
    charge=charge if charge is not None else {'currency':'LOCAL','basis':'unknown','micros':None}
    need(set(stages)<=set(STAGES),'unknown stage')
    stages={k:stages.get(k)for k in STAGES}
    if not run_id:run_id=hash_obj([component,task_id,version,provider,attempt,input_hash,source,started_at])[:32]
    return validate(dict(locals(),schema=SCHEMA,accepted=stages['deliver']))
def rows(text):
    seen={}
    for s in text.splitlines():
        if not s.strip():continue
        x=validate(json.loads(s));r=x['run_id']
        if r in seen:need(x==seen[r],'two different events share a run_id');continue
        seen[r]=x;yield x
def build_schema():
    text={'type':'string','minLength':1,'maxLength':170}
    money={'type':['integer','null']}
    tri={'type':['boolean','null']}
    def obj(props):return {'type':'object','additionalProperties':False,'required':list(props),'properties':props}
    body=obj({'schema':{'const':SCHEMA},**{k:text for k in ['run_id','task_id','component','provider','version','family']},
              'attempt':{'type':'integer','minimum':1},'input_hash':{'type':'string','pattern':'^[0-9a-f]{64}$'},'constraints':{'type':'object'},
              'source':{'enum':list(SOURCES)},'model_requested':{'type':['string','null']},'model_returned':{'type':['string','null']},
              'started_at':{'type':'string','format':'date-time'},'duration_ms':{'type':['integer','null'],'minimum':0},
              'stages':obj({k:tri for k in STAGES}),'accepted':tri,
              'charge':obj({'micros':money,'currency':{'enum':['CNY','USD','EUR','LOCAL']},'basis':{'enum':['invoice','estimate','external_zero','virtual','unknown']}}),
              'evidence':{'type':'array','minItems':1,'items':{'type':'string','minLength':1}}})
    return {'$schema':'https://json-schema.org/draft/2020-12/schema','title':'Task evidence 1.0',**body}
if __name__=='__main__':print(json.dumps(build_schema(),indent=2))
