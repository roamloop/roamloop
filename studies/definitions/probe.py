"""List local MCP tool declarations. No tool calls, URLs, account tokens or interactive profiles."""
from __future__ import annotations
import argparse, concurrent.futures, hashlib, json, os, queue, shutil, subprocess, sys
import tempfile, threading, time
from pathlib import Path

# Fixed, explicit public packages. No shell, free-form commands or tool invocation.
SOURCES = {
 'filesystem':('@modelcontextprotocol/server-filesystem',['.']),
 'memory':('@modelcontextprotocol/server-memory',[]),
 'thinking':('@modelcontextprotocol/server-sequential-thinking',[]),
 'everything':('@modelcontextprotocol/server-everything',[]),
 'playwright':('@playwright/mcp',['--isolated']),
 'devtools':('chrome-devtools-mcp',['--no-usage-statistics','--no-performance-crux']),
 'context7':('@upstash/context7-mcp',[]),
 'notion':('@notionhq/notion-mcp-server',[]),
 'time':('py:mcp-server-time',['--local-timezone=UTC']),
 'git':('py:mcp-server-git',[]),
 'fetch':('py:mcp-server-fetch',[]),
 'excel':('py:excel-mcp-server',['stdio']),
}
MODERN = '2026-07-28'
LEGACY = '2025-11-25'
CLIENT = {'name':'definition-measurement','version':'1.0.0'}
META = {'io.modelcontextprotocol/protocolVersion':MODERN,
        'io.modelcontextprotocol/clientInfo':CLIENT,
        'io.modelcontextprotocol/clientCapabilities':{}}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dense(data):return json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def read(stream,q):
    try:
        while chunk:=stream.readline(4*1024*1024+1):
            if len(chunk)>4*1024*1024:break
            try:
                reply=json.loads(chunk)
            except Exception:continue
            if isinstance(reply,dict) and 'id' in reply:q.put(reply)
    finally:q.put(None)

def list_only(proc):
    q=queue.Queue(maxsize=25)
    thread=threading.Thread(target=read,args=(proc.stdout,q),daemon=True)
    thread.start()
    seq=0
    def rpc(method,params,notice=False):
        nonlocal seq
        if method not in ('initialize','notifications/initialized','server/discover','tools/list'):
            raise ValueError('Protocol operation not allowed')
        seq+=1
        pkt={'jsonrpc':'2.0','method':method,'params':params}
        if not notice:pkt['id']=seq
        proc.stdin.write(dense(pkt)+b'\n')
        proc.stdin.flush()
        if notice:return
        end=time.monotonic()+16
        for _ in range(30):
            try:r=q.get(timeout=max(.01,end-time.monotonic()))
            except queue.Empty:raise TimeoutError('Timeout in '+method)
            if r is None:raise RuntimeError('No reply to '+method)
            if r.get('id')==seq and r.get('jsonrpc')=='2.0':return r
        raise ValueError('Too many unrelated replies')
    d=rpc('server/discover',{'_meta':META})
    version=None
    if MODERN in d.get('result',{}).get('supportedVersions',[]):
        version=MODERN
        meta={'_meta':META}
    else:
        hello=rpc('initialize',{'protocolVersion':LEGACY,'clientInfo':CLIENT,'capabilities':{}})
        if 'error'in hello:raise ValueError('Initialize failed')
        version=hello['result']['protocolVersion']
        if version not in (LEGACY,'2025-06-18','2025-03-26','2024-11-05'):
            raise ValueError('Unexpected legacy revision')
        rpc('notifications/initialized',{},True)
        meta={}
    rows=[];cursor=None
    for page in range(30):
        args=dict(meta)
        if cursor:args['cursor']=cursor
        part=rpc('tools/list',args)
        if 'error'in part:raise ValueError('tools/list error '+str(part['error'].get('code')))
        r=part['result']
        if not isinstance(r['tools'],list):raise ValueError('Expected tool array')
        rows.extend(r['tools'])
        cursor=r.get('nextCursor')
        if not cursor:break
    if not rows or cursor:raise ValueError('Empty or incomplete list')
    if len(set(t['name'] for t in rows))!=len(rows):raise ValueError('Duplicate tool names')
    return dict(protocol=version,pages=page+1,tools=rows)

def sandbox(base,tmp):
    # macOS sandbox-exec profile is generated from the dedicated study path only.
    if sys.platform!='darwin' or not Path('/usr/bin/sandbox-exec').is_file():
        raise RuntimeError('Use an offline macOS test host for live capture. Portable analysis accepts saved JSON.')
    safe=lambda p:json.dumps(str(p),ensure_ascii=False)
    folders=['/usr','/System','/Library','/private/etc','/private/var/db/timezone','/opt/homebrew','/dev',str(base)]
    read=' '.join('(subpath '+safe(p)+')' for p in folders)
    profile=f'''(version 1)
(deny default)
(allow process* sysctl-read mach-lookup ipc-posix-shm* signal)
(allow file-read-metadata)
(allow file-read* (literal "/") (subpath "/private/var/db/dyld") {read})
(allow file-read* file-write* (subpath {safe(tmp)}) (literal "/dev/null"))
(deny network*)'''
    return ['/usr/bin/sandbox-exec','-p',profile]

def capture(key,home,dest):
    package,args=SOURCES[key]
    node=shutil.which('node')
    assert node
    if package.startswith('py:'):
        name=package[3:]
        info=json.loads((home/'pydir/install.json').read_bytes())['install']
        ver=next(i['metadata']['version']for i in info if i['metadata']['name'].replace('_','-').lower()==name)
        cmd=[str(home/'py/bin/python'),'-I','-B',str(home/'py/bin'/name)]
    else:
        name=package
        root=home/'npm/node_modules'/package
        metadata=json.loads((root/'package.json').read_bytes())
        assert metadata['name']==name
        ver=metadata['version'];executable=next(iter(metadata['bin'].values()))
        entry=(root/executable).resolve()
        if not entry.is_relative_to(root):raise ValueError('Nonlocal entry')
        cmd=[node,str(entry)]
    with tempfile.TemporaryDirectory(prefix='blank-',dir=home) as folder:
        tmp=Path(folder)
        env={'HOME':folder,'TMPDIR':folder,'LANG':'en_US.UTF-8','TZ':'UTC','CI':'1','NO_COLOR':'1',
            'XDG_CACHE_HOME':folder,'XDG_CONFIG_HOME':folder,'GIT_CONFIG_NOSYSTEM':'1',
            'DISABLE_TELEMETRY':'true','DO_NOT_TRACK':'1','PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD':'1',
            'PATH':str(Path(node).parent)+':/usr/bin:/bin'}
        with (tmp/'stderr').open('w+b')as err:
            proc=subprocess.Popen(sandbox(home,tmp)+cmd+args,cwd=tmp,env=env,stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=err,start_new_session=True)
            try:
                snap=list_only(proc)
            except Exception:
                err.seek(0)
                (dest/(key+'.err')).write_bytes(err.read(8192))
                raise
            finally:
                try:proc.stdin.close()
                except BrokenPipeError:pass
                try:proc.wait(timeout=1.25)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=4)
                proc.stdout.close()
    raw=dense({'tools':snap.pop('tools')})
    report=dict(key=key,package=name,version=ver,**snap,bytes=len(raw),
        sha256=sha(raw),count=len(json.loads(raw)['tools']))
    (dest/(key+'.json')).write_bytes(raw)
    (dest/(key+'.meta.json')).write_bytes(dense(report))
    print(key,ver,report['protocol'],report['count'],len(raw),flush=True)
    return report

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('environment',type=Path)
    ap.add_argument('output',type=Path)
    ap.add_argument('--tools',nargs='+',choices=list(SOURCES))
    a=ap.parse_args()
    home=a.environment.resolve()
    if not (home/'npm/package-lock.json').is_file() or home==Path.home():raise ValueError('Provide the prepared study environment')
    dest=a.output.resolve();dest.mkdir(exist_ok=False,parents=True)
    failed=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(capture,key,home,dest):key for key in (a.tools or SOURCES)}
        for job in concurrent.futures.as_completed(jobs):
            try:job.result()
            except Exception as ex:
                failed.append(jobs[job])
                print('Failed',jobs[job],type(ex).__name__,str(ex)[:115],flush=True)
    if failed:raise SystemExit(1)
