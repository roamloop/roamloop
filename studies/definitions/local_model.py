"""Load an already-present checkpoint. Reuse only exact token prefixes. No network."""
from __future__ import annotations
import hashlib,json,os,sys,time
from importlib.metadata import version
from pathlib import Path
from frontier import sha,dense
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'shared'))
from experiments import Weights

class Greedy:
    def __init__(self,path,progress=False):
        os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
        import mlx.core as mx
        from mlx_lm import load
        self.mx=mx
        self.progress=progress
        chk=Weights(path)
        if chk.sha!='2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f':
            raise ValueError('Use the pinned local MLX revision for this experiment')
        self.spec={'source':'local_weights','model_requested':chk.identity,'model_returned':None,
            'weights_sha256':chk.sha,'config_hash':chk.config_hash,
            'runtime':{p:version(p) for p in ('mlx','mlx-lm','transformers','tokenizers')},
            'generation':{'sampler':'greedy','thinking':False,'prefill':512,'kv':'native'}}
        self.model,self.tok=load(str(path),tokenizer_config={'trust_remote_code':False})
        mx.set_cache_limit(512*1024*1024)
        self.reset()
    def reset(self):
        from mlx_lm.models.cache import make_prompt_cache
        self.cache=make_prompt_cache(self.model)
        self.prefix=[]
        self.mx.synchronize()
        self.mx.clear_cache()
    def chat(self,messages,limit=144):
        from mlx_lm import stream_generate
        from mlx_lm.models.cache import trim_prompt_cache
        from mlx_lm.sample_utils import make_sampler
        import shutil
        ids=self.tok.apply_chat_template(messages,add_generation_prompt=True,tokenize=True,enable_thinking=False)
        if hasattr(ids,'input_ids'):ids=ids.input_ids
        ids=list(ids)
        if len(ids)>65536:raise ValueError('Input too long for the local replay')
        shared=0
        for a,b in zip(self.prefix,ids[:-1]):
            if a!=b:break
            shared+=1
        offsets={c.offset for c in self.cache}
        if len(offsets)!=1 or min(offsets)<shared:raise RuntimeError('Uneven cache')
        discard=min(offsets)-shared
        if discard:
            removed=trim_prompt_cache(self.cache,discard)
            if removed!=discard:raise RuntimeError('Unexpected prefix trim')
        last=[0]
        started=time.monotonic()
        def progress(n,total):
            if self.mx.get_active_memory()>15*1024**3:raise RuntimeError('Local memory ceiling')
            if n-last[0]>=8192:
                if shutil.disk_usage('.').free<6*1024**3:raise RuntimeError('Local disk ceiling')
                last[0]=n
                if self.progress:print('prefill',n,total,'active_MiB',self.mx.get_active_memory()>>20,flush=True)
        text='';count=0
        for packet in stream_generate(self.model,self.tok,ids[shared:],max_tokens=limit,
                sampler=make_sampler(temp=0),prompt_cache=self.cache,prefill_step_size=512,
                prompt_progress_callback=progress):
            text+=packet.text
            count=packet.generation_tokens
        self.mx.synchronize()
        self.prefix=ids
        if not count:raise RuntimeError('No result')
        return {'response':text,'status':'limit' if packet.finish_reason=='length' else 'ok',
            'input_tokens':len(ids),'output_tokens':count,'prefix_tokens':shared,
            'input_digest':sha(dense(ids).encode()),'elapsed_ms':round(1000*(time.monotonic()-started))}
