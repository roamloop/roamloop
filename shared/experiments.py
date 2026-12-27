"""Shared text trials. CLI uses model_port.flags(). CI replaces providers with fixtures."""
from __future__ import annotations
import hashlib, json, os, time
from datetime import datetime,timezone
from pathlib import Path
from model_port import pack,key,check,model_id,from_args,flags
MLX_REVS={'e240c0bdc0ebb0681bf0da0f98d9719fd6ebe269a3633f81542c13e81345651d':'mlx-community/Qwen3-4B-4bit@4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25',
'2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f':'mlx-community/Qwen3-4B-Instruct-2507-4bit@50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b'}
def file_digest(file):
    h=hashlib.sha256()
    with file.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
class Weights:
    def __init__(self,folder):
        self.folder=folder.resolve()
        check(self.folder.is_dir() and (self.folder/'model.safetensors').is_file(),'A local single-file MLX model directory is required.')
        self.sha=file_digest(self.folder/'model.safetensors')
        self.identity=MLX_REVS.get(self.sha,'local-'+self.sha)
        self.model=None
        for name in ('config.json','tokenizer_config.json'):
            check('auto_map' not in json.loads((folder/name).read_text('utf8')),'Custom code not supported.')
        self.config_hash=key([file_digest(folder/n) for n in ('config.json','tokenizer_config.json','tokenizer.json')])
    def chat(self,messages,seed,limit):
        os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
        import mlx.core as mx
        from mlx_lm import load,stream_generate
        from mlx_lm.sample_utils import make_sampler
        from importlib.metadata import version
        if self.model is None:
            self.model=load(str(self.folder),tokenizer_config={'trust_remote_code':False})
        m,t=self.model
        ids=t.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=False)
        if hasattr(ids,'input_ids'):ids=ids.input_ids
        check(len(ids)<=8192,'Local input too long.')
        sampler=make_sampler(temp=.7,top_p=.8,top_k=20)
        mx.random.seed(seed)
        ts=time.monotonic();res='';stop=None;n=0
        for x in stream_generate(m,t,ids,max_tokens=limit,sampler=sampler):
            res+=x.text;n=x.generation_tokens;stop=getattr(x,'finish_reason',None)
        return dict(response=res,source='local_weights',model_requested=self.identity,model_returned=None,
            identity_status='weights',weights_sha256=self.sha,config_hash=self.config_hash,
            settings={'seed':seed,'temperature':.7,'top_p':.8,'top_k':20,'limit':limit},
            runtime={a:version(a)for a in ['mlx','mlx-lm','tokenizers','transformers']},
            status='limit' if stop=='length' else 'ok',elapsed_ms=round((time.monotonic()-ts)*1000),
            input_tokens=len(ids),output_tokens=n,ids_hash=key(list(ids)),currency='LOCAL',fee_micros=0)
def args(p):
    flags(p)
    p.add_argument('--local-weights',type=Path)
    p.add_argument('--max-calls',type=int,default=0)
    p.add_argument('--out',type=Path)
    p.add_argument('--api-options',choices=['portable','seeded'],default='portable',
                   help='portable sends just model, messages and generation cap; seeded includes temperature, top_p and seed')
def record(jobs,options):
    """Call a local or compatible model. Job is {label,seed,limit,messages,meta}. Never add meta to a request."""
    check(options.max_calls>=0,'Use a positive --max-calls to run.')
    check(not(options.live and options.local_weights),'Choose one model route.')
    check(len({j['label']for j in jobs})==len(jobs),'duplicate job label')
    if not options.max_calls:
        print(pack({'planned':len(jobs),'network':False,'invocations':0}));return []
    out=options.out
    check(out and not out.is_symlink(),'Choose a private --out JSONL file.')
    for j in jobs:
        check(set(j)=={'label','seed','messages','limit','meta'},'unexpected job field')
        check(type(j['limit'])==int and 1<=j['limit']<=8192,'limit out of range')
    engine=Weights(options.local_weights) if options.local_weights else from_args(options)
    local=isinstance(engine,Weights)
    scope=['local_weights',engine.identity,engine.config_hash]if local else[engine.dst[3],key(engine.dst),engine.model,options.api_options,options.token_field]
    manifest=key(['experiment-1',scope,jobs])
    index={j['label']:j for j in jobs}
    out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    lock=out.with_suffix(out.suffix+'.lock')
    with lock.open('x')as l:l.write(str(os.getpid()))
    try:
        done={}
        if out.exists():
            with out.open('r',encoding='utf8')as f:
                for line in f:
                    r=json.loads(line);n=r['label']
                    check(n not in done and n in index and r['manifest']==manifest and key(index[n])==r['job_hash'],'incompatible journal; choose another file')
                    done[n]=r
        count=0
        for j in jobs:
            if j['label'] in done:continue
            if count>=options.max_calls:break
            started=datetime.now(timezone.utc).isoformat(timespec='milliseconds')
            if local:reply=engine.chat(j['messages'],j['seed'],j['limit'])
            else:
                pars={'seed':j['seed'],'temperature':.7,'top_p':.8}if options.api_options=='seeded'else{}
                reply=engine.chat(j['messages'],trial=j['label'],max_tokens=j['limit'],params=pars)
                reply['settings']={**pars,'limit':j['limit']}
            r={**reply,'manifest':manifest,'label':j['label'],'job_hash':key(j),'meta':j['meta'],'started_at':started}
            with os.fdopen(os.open(out,os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o600),'a',encoding='utf8')as f:
                f.write(pack(r)+'\n');f.flush();os.fsync(f.fileno())
            done[j['label']]=r;count+=1
            if count%24==1 or len(done)==len(jobs):print('completed',len(done),len(jobs),flush=True)
        return list(done.values())
    finally:lock.unlink(missing_ok=True)
