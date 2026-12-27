"""A single, opt-in chat adapter for local experiments. No network or imports from SDKs on import."""
from __future__ import annotations
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal,InvalidOperation
import argparse,hashlib,http.client,json,os,re,sqlite3,time,ipaddress
from pathlib import Path
from urllib.parse import urlsplit

VERSION=1
ORIGINS=('official','local_server','third_party_compatible','local_weights')
LIMIT=8*1024*1024
MAX_MICROS=10**14
class ConfigError(ValueError):pass
class BudgetStop(RuntimeError):pass
class Pending(RuntimeError):pass
class Offline(RuntimeError):pass

def check(x,text):
    if not x:raise ConfigError(text)
def money(value):
    s=str(value)
    check(bool(re.fullmatch(r'(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,6})?',s)),'Use a nonnegative amount with up to six decimals.')
    z=int(Decimal(s)*1000000);check(z<MAX_MICROS,'Amount out of range.');return z
def pack(v):
    return json.dumps(v,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':'))
def key(v):return hashlib.sha256(pack(v).encode()).hexdigest()
def model_id(s):
    check(isinstance(s,str) and bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/+@~-]{0,179}',s)) and not s.lower().startswith(('sk-','ghp_','xoxb-')),'Invalid model identifier.')
    return s

# Domain AND chat path. An official destination alone does not attest to the model behind it.
OFFICIAL={
 ('api.openai.com','/v1/chat/completions'):'openai',
 ('api.deepseek.com','/chat/completions'):'deepseek',
 ('api.deepseek.com','/v1/chat/completions'):'deepseek',
 ('generativelanguage.googleapis.com','/v1beta/openai/chat/completions'):'google',
}
LOOPBACK={'localhost':'127.0.0.1','127.0.0.1':'127.0.0.1','::1':'::1'}
def split_url(url):
    check(isinstance(url,str) and url and url.isascii() and all(32<ord(c)<127 for c in url)
          and not any(x in url for x in ['?','#','\\','%','@']),'Invalid URL. Omit credentials, query and fragment.')
    try:
        u=urlsplit(url)
        host=u.hostname
        port=u.port
    except ValueError:raise ConfigError('Invalid host or port.')from None
    check(u.scheme in ('https','http') and host and u.username is None and u.password is None,'Use an HTTP(S) root without credentials.')
    check(u.netloc.lower()==('['+host+']'if ':'in host else host)+(':'+str(port)if port is not None else ''),'Non-canonical host or port.')
    if host not in LOOPBACK:
        check(len(host)<=253 and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',part)for part in host.split('.')),'Invalid host.')
        if re.fullmatch('[0-9.]+',host) or re.match(r'^0x',host):
            try:ip=ipaddress.ip_address(host)
            except ValueError:raise ConfigError('Invalid numeric address.')from None
            check(not ip.is_loopback and not ip.is_unspecified,'For loopback use localhost, 127.0.0.1 or [::1].')
    check(port is None or 0<port<65536,'Invalid port.')
    return u,host,port
def target(url):
    u,host,port=split_url(url)
    local=host in LOOPBACK
    check(u.scheme=='https' or local,'Plain HTTP is restricted to literal loopback addresses.')
    port=port or (443 if u.scheme=='https' else 80)
    path=u.path.removesuffix('/')
    check(re.fullmatch(r'[/a-zA-Z0-9_.~-]*',path) and not any(s in ('.','..') for s in path.split('/')) and '//' not in u.path,'Invalid API path.')
    if not path and host!='api.deepseek.com':path='/v1'
    if not path.endswith('/chat/completions'):path+='/chat/completions'
    if local:
        # Never resolve localhost through the system name service.
        return LOOPBACK[host],port,path,'local_server',u.scheme
    source='official' if port==443 and (host,path) in OFFICIAL else 'third_party_compatible'
    return host,port,path,source

def proxy_target(value):
    if value is None:return None
    u,host,port=split_url(value)
    check(u.scheme=='http' and u.path in ('','/'),'Use an HTTP CONNECT proxy root without credentials.')
    return LOOPBACK.get(host,host),port or 80
def prior_ids(dst,payload,trial):
    # Keep hits and unresolved reservations created before adding DeepSeek and Google.
    host,port,path,src=dst[:4]
    if src=='official' and host!='api.openai.com':
        paths=('/chat/completions','/v1/chat/completions') if host=='api.deepseek.com'else(path,)
        return [key([VERSION,(host,port,p,s),payload,trial]) for p in paths for s in ('official','third_party_compatible')]
    if src=='local_server' and dst[4]=='https':
        hosts=('localhost',host) if host=='127.0.0.1' else (host,)
        return [key([VERSION,(h,port,path,'third_party_compatible'),payload,trial]) for h in hosts]
    return []

def unique_fields(items):
    # A second model or choices field would silently replace the first in json.loads.
    result=dict(items)
    check(len(result)==len(items),'Duplicate response field.')
    return result

def post(dst,body,auth,timeout,proxy=None):
    host,port,path,src=dst[:4]
    if src=='local_server':
        check(not proxy,'Loopback targets do not use proxies.')
        factory=http.client.HTTPConnection if dst[4]=='http' else http.client.HTTPSConnection
        conn=factory(host,port,timeout=timeout)
    elif proxy:
        conn=http.client.HTTPSConnection(*proxy,timeout=timeout)
        conn.set_tunnel(host,port)
    else:conn=http.client.HTTPSConnection(host,port,timeout=timeout)
    headers={'Content-Type':'application/json','Accept':'application/json'}
    if auth:headers['Authorization']='Bearer '+auth
    with closing(conn) as c:
        c.request('POST',path,body=pack(body).encode(),headers=headers)
        with c.getresponse() as resp:
            if resp.status!=200:raise RuntimeError('provider rejected the request')
            raw=resp.read(LIMIT+1)
            check(len(raw)<=LIMIT,'Oversized provider reply.')
            # Gather repeated fields as well as distinct aliases. Keep the existing
            # scalar return for the common case of one unambiguous identifier.
            names=('x-model-id','x-model','openai-model','x-openai-model')
            heads=list(dict.fromkeys(h.strip() for k in names for h in resp.headers.get_all(k,[]) if h.strip()))
            header=heads if len(heads)>1 else heads[0] if heads else None
            return json.loads(raw,object_pairs_hook=unique_fields),header

def accounting(payload):
    """Retain explicit provider counts only. A missing or conflicting count is unknown."""
    fields = {
        'cached_tokens': ('usage.prompt_tokens_details.cached_tokens', 'usage.input_tokens_details.cached_tokens',
                          'usage.cached_tokens', 'usage.cache_read_input_tokens','usage.prompt_cache_hit_tokens',
                          'usageMetadata.cachedContentTokenCount', 'usage.cachedContentTokenCount'),
        'cache_write_tokens': ('usage.cache_creation_input_tokens','usage.prompt_tokens_details.cache_creation_tokens'),
        'reasoning_tokens': ('usage.completion_tokens_details.reasoning_tokens', 'usage.reasoning_tokens',
                             'usageMetadata.thoughtsTokenCount', 'usage.thoughtsTokenCount'),
    }
    result = {}
    for name, paths in fields.items():
        stated = {}
        for path in paths:
            value = payload
            for step in path.split('.'):
                value = value.get(step) if type(value) is dict else None
            if value is not None:
                check(type(value) is int and 0 <= value <= 10**10, 'Unexpected usage field.')
                stated[path] = value
        unique = set(stated.values())
        result[name] = next(iter(unique)) if len(unique)==1 else None
        result[name + '_source'] = ('conflict' if len(unique)>1 else next(iter(stated),None))
    return result

def normalize(payload,header):
    body=payload.get('model')
    headers=header if isinstance(header,list) else [header]
    ids=[model_id(a) for a in headers if a is not None and a!='']
    models=([model_id(body)] if body is not None and body!='' else [])+ids
    check(len(payload.get('choices',[]))==1,'Expected one choice.')
    choice=payload['choices'][0];text=choice['message'].get('content')
    if text is None and choice.get('finish_reason') in ('length','content_filter','tool_calls','function_call'):text=''
    check(isinstance(text,str),'Missing text.')
    usage=payload.get('usage') or {}
    counts=[]
    for k in ('prompt_tokens','completion_tokens'):
        n=usage.get(k)
        check(n is None or type(n)==int and 0<=n<=10**10,'Unexpected token count.')
        counts.append(n)
    stop=choice.get('finish_reason')
    reasons={'stop','length','tool_calls','function_call','content_filter','refusal','end_turn','max_tokens','tool_use'}
    # A provider may emit a native call in place of the text we requested.
    # Record its presence, never the call, arguments or reasoning field.
    native=bool(choice['message'].get('tool_calls') or choice['message'].get('function_call'))
    return dict(response=text,model_returned=models[0]if models else None,
                finish_reason=stop if isinstance(stop,str) and stop in reasons else None,
                native_call=native,
                model_body=body or None,model_header=ids[0] if ids else None,
                **({'model_headers':ids} if len(ids)>1 else {}),
                identity_status='missing'if not models else 'conflict'if len(set(models))>1 else 'reported',
                status={'stop':'ok','length':'limit'}.get(choice.get('finish_reason'),'other'),
                input_tokens=counts[0],output_tokens=counts[1],**accounting(payload))
def safe_db(path):
    path=Path(path).expanduser()
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    check(not path.is_symlink(),'Cache cannot be a symbolic link.')
    if not path.exists():
        try:
            fd=os.open(str(path),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        except FileExistsError:pass
    check(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1,'Use a dedicated private cache.')
    if os.name=='posix':
        check(path.stat().st_uid==os.getuid() and path.stat().st_mode&0o077==0,'Cache must be owned by you with mode 600.')
    db=sqlite3.connect(path,timeout=15,isolation_level=None)
    db.execute('PRAGMA synchronous=FULL')
    db.execute("CREATE TABLE IF NOT EXISTS calls_v1(id TEXT PRIMARY KEY, currency TEXT NOT NULL, ceiling INTEGER NOT NULL, state TEXT NOT NULL, at INTEGER NOT NULL, result TEXT)")
    return db

class Port:
    """Counters persist across processes. Only a confirmed response becomes a cache hit."""
    def __init__(self,*,base_url,model,cache,max_budget='0',max_call_cost=None,currency='USD',live=False,
                 timeout=60,send=post,token_field='max_completion_tokens',proxy=None,proxy_env=False,local_free=False):
        self.dst=target(base_url);self.model=model_id(model);self.cache=Path(cache)
        self.local=self.dst[3]=='local_server'
        check(not (proxy_env and proxy is not None),'Choose --proxy or --proxy-env.')
        if self.local:
            check(proxy is None,'Do not route loopback calls via a proxy.')
            self.proxy=None
        else:
            self.proxy=proxy_target(os.getenv('HTTPS_PROXY','') if proxy_env else proxy)
        self.local_free=local_free
        self.live=live;self.budget=money(max_budget);self.ceiling=money(max_call_cost or '0')
        check(not local_free or (self.local and not self.budget and not self.ceiling),'--local-free requires loopback and a zero allowance.')
        check(currency in ('USD','CNY','EUR'),'Unsupported ledger currency.')
        check(type(timeout)==int and 1<=timeout<=600,'Timeout out of range.')
        check(token_field in ('max_tokens','max_completion_tokens'),'Unknown token option.')
        self.currency=currency;self.timeout=timeout;self.send=send;self.token_field=token_field
    def balance(self):
        with closing(safe_db(self.cache)) as db:
            previous=db.execute("SELECT currency,coalesce(SUM(ceiling),0),COUNT(*),SUM(CASE WHEN state!='done' THEN 1 ELSE 0 END) FROM calls_v1 GROUP BY currency").fetchall()
            check(all(x[0]==self.currency for x in previous),'One currency per cache.')
            used,n,pending=previous[0][1:]if previous else (0,0,0)
            return dict(currency=self.currency,used_ceiling_micros=used,remaining_micros=max(0,self.budget-used),calls=n,unresolved=pending)
    def chat(self,messages,*,trial='once',max_tokens=256,params=None):
        check(isinstance(messages,list) and messages and all(isinstance(x,dict) and set(x)=={'role','content'} and x['role']in ('system','user','assistant') and isinstance(x['content'],str)for x in messages),'Text messages only.')
        check(type(max_tokens)==int and 0<max_tokens<=65536,'Invalid output limit.')
        check(type(trial)==str and 0<len(trial)<=240,'Each sample needs a stable trial label.')
        p=params or {}
        check(type(p)==dict and set(p)<={'seed','temperature','top_p'},'Unsupported sampling option.')
        if 'seed'in p:check(type(p['seed'])==int and 0<=p['seed']<2**31,'Invalid seed.')
        for k,lo,hi in [('temperature',0,2),('top_p',0,1)]:
            if k in p:check(type(p[k]) in (int,float) and lo<=p[k]<=hi,'Invalid sampling value.')
        payload={'model':self.model,'messages':messages,self.token_field:max_tokens,**p}
        check(len(pack(payload).encode())<=LIMIT,'Oversized payload.')
        rid=key([VERSION,self.dst,payload,trial])
        with closing(safe_db(self.cache))as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                seen=None
                for check_id in dict.fromkeys([rid]+prior_ids(self.dst,payload,trial)):
                    seen=db.execute("SELECT state,result,currency,ceiling FROM calls_v1 WHERE id=?",(check_id,)).fetchone()
                    if seen:break
                if seen:
                    check(seen[2]==self.currency,'Use the same currency for this cache.')
                    if seen[0]!='done':raise Pending('Already reserved or provider outcome unknown. Do not resend. '+rid[:12])
                    result=json.loads(seen[1],object_pairs_hook=unique_fields)
                    check(result.get('request_ref')==check_id and result.get('model_requested')==self.model
                          and result.get('currency')==self.currency and result.get('ceiling_micros')==seen[3],
                          'Cached reply does not match its reservation. Do not resend.')
                    db.commit()
                    return {**result,'cache_hit':True,'new_reservation_micros':0}
                if not self.live:raise Offline('Offline, no cached reply.')
                check(not db.execute("SELECT 1 FROM calls_v1 WHERE currency!=? LIMIT 1",(self.currency,)).fetchone(),'One currency per cache.')
                total=db.execute("SELECT coalesce(sum(ceiling),0) FROM calls_v1").fetchone()[0]
                if not self.local_free and (self.ceiling<=0 or total+self.ceiling>self.budget):
                    raise BudgetStop('No unreserved allowance. No request sent.')
                auth=os.getenv('LOCAL_API_KEY' if self.local else 'API_KEY','')
                check((self.local or auth) and auth.isascii() and all(32<ord(c)<127 for c in auth),'Missing or invalid API credential.')
                db.execute("INSERT INTO calls_v1 VALUES(?,?,?,?,?,NULL)",(rid,self.currency,self.ceiling,'pending',int(time.time())))
                db.commit()
            except Exception:
                db.rollback();raise
        # Even a crash here cannot silently release or repeat the call.
        start=time.monotonic()
        try:
            kwargs={'proxy':self.proxy} if self.proxy else {}
            payload_out,reported=self.send(self.dst,payload,auth,self.timeout,**kwargs)
            result=normalize(payload_out,reported)
            if len(auth)>=8 and auth in pack(result):raise ConfigError('Refusing reflected credential.')
            result.update(source=self.dst[3],endpoint_ref=key(self.dst)[:16],request_ref=rid,
                          model_requested=self.model,currency=self.currency,fee_micros=0 if self.local_free else None,
                          fee_basis='user_declared_local' if self.local_free else 'unknown',
                          provider=OFFICIAL.get((self.dst[0],self.dst[2])) if self.dst[3]=='official' else None,
                          ceiling_micros=self.ceiling,elapsed_ms=round((time.monotonic()-start)*1000))
            with closing(safe_db(self.cache)) as db:
                changed=db.execute("UPDATE calls_v1 SET state='done',result=? WHERE id=? AND state='pending'",(pack(result),rid)).rowcount
                check(changed==1,'Unexpected ledger state.')
        except Exception:
            raise Pending('Provider outcome unknown. Reservation retained, no automatic retry. '+rid[:12])from None
        return {**result,'cache_hit':False,'new_reservation_micros':self.ceiling}

def flags(p):
    p.add_argument('--max-budget',default='0',help='Cumulative allowance for this cache, in units of --currency. Default 0.')
    p.add_argument('--max-call-cost',help='Required for paid calls. Conservative all-in ceiling per request in the same currency.')
    p.add_argument('--currency',choices=('USD','CNY','EUR'),default='USD')
    p.add_argument('--cache',type=Path,default=Path.home()/'.cache'/'task-evidence'/'responses-v1.sqlite3')
    p.add_argument('--live',action='store_true',help='Opt in to network calls on cache miss.')
    p.add_argument('--token-field',choices=('max_tokens','max_completion_tokens'),default='max_completion_tokens')
    p.add_argument('--http-timeout',type=int,default=60)
    proxies=p.add_mutually_exclusive_group()
    proxies.add_argument('--proxy',metavar='http://HOST:PORT',help='HTTP CONNECT tunnel for remote HTTPS endpoints only. No credentials.')
    proxies.add_argument('--proxy-env',action='store_true',help='Read HTTPS_PROXY for remote HTTPS endpoints. Ignored for local servers.')
    p.add_argument('--local-free',action='store_true',help='With --live, declare a local server with no upstream fees. Loopback only.')
def from_args(a,model=None):
    return Port(base_url=os.getenv('BASE_URL','https://api.openai.com/v1'),model=model or os.getenv('MODEL',''),
                cache=a.cache,max_budget=a.max_budget,max_call_cost=a.max_call_cost,currency=a.currency,live=a.live,
                timeout=a.http_timeout,token_field=a.token_field,proxy=getattr(a,'proxy',None),
                proxy_env=getattr(a,'proxy_env',False),local_free=getattr(a,'local_free',False))
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    flags(cli);cli.add_argument('input',type=Path);cli.add_argument('--trial',default='once')
    args=cli.parse_args()
    try:
        port=from_args(args);data=json.loads(args.input.read_text('utf8'))
        print(pack(port.chat(data,trial=args.trial)))
    except (ValueError,RuntimeError,OSError) as e:cli.exit(1,str(e)+'\n')
