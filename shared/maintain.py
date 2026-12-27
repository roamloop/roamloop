"""Offline verification and evidence review. No network feeds or background processes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
STUDY=ROOT/'studies/definitions'

def need(ok,message):
    if not ok:
        raise ValueError(message)

def unique(values):
    data=dict(values)
    need(len(data)==len(values),'Duplicate field')
    return data

def review(data):
    """Summaries only. Do not infer zero activity from an absent observation."""
    example=json.loads((HERE/'review.example.json').read_bytes())
    need(type(data) is dict and set(data)==set(example),'Use only the aggregate fields in review.example.json')
    for field,value in data.items():
        if value is None:continue
        if field in ('positive_contribution','second_purchase_window_closed'):
            need(type(value) is bool,'Use true, false or null for '+field)
            continue
        limit=10 if field in ('first_ten_users','returned_with_new_task','first_ten_quotes','paid_once','paid_new_version') else 10**8
        need(type(value)is int and 0<=value<=limit,'Unexpected count in '+field)
    for child,parent in [('returned_with_new_task','first_ten_users'),('paid_once','first_ten_quotes'),
                         ('paid_new_version','paid_once'),('first_ten_users','external_first_result')]:
        if data[child] is not None:
            need(data[parent] is not None and data[child]<=data[parent],'Check cohort and denominator: '+child)
    age,offer=data['days_since_release'],data['days_since_offer']
    initial,cohort,repeat,teams=[data[k] for k in ('external_first_result','first_ten_users','returned_with_new_task','adopting_teams')]
    quotes,paid,repurchase=[data[k] for k in ('first_ten_quotes','paid_once','paid_new_version')]
    closed=data['second_purchase_window_closed']
    if closed is True:need(offer is not None and offer>=60,'Purchase window is not mature')
    if age is None:
        need(all(x is None for x in (initial,cohort,repeat,teams)),'Give the public release age for adoption data')
    if offer is None:
        need(all(x is None for x in (quotes,paid,repurchase,closed,data['positive_contribution'])),'Give the offer age for sales data')
    stages={}
    def checkpoint(day):
        return 'not-started' if age is None else 'not-due' if age<day else None
    stages['day7']=checkpoint(7) or ('unknown' if initial is None else 'keep' if initial else 'improve-entry')
    stages['day30']=checkpoint(30) or ('unknown' if cohort is None else 'check-distribution' if cohort<10 else
                       'unknown' if repeat is None else 'keep' if repeat>=3 else 'merge')
    if offer is None:sales='not-started'
    elif offer<30:sales='not-due'
    elif quotes is None:sales='unknown'
    elif quotes<10:sales='check-distribution'
    elif paid is None:sales='unknown'
    elif paid<3:sales='stop-offer'
    elif closed is not True:sales='await-mature-window'
    elif repurchase is None:sales='unknown'
    elif repurchase<2:sales='one-off-only'
    elif data['positive_contribution'] is None:sales='costs-unknown'
    elif not data['positive_contribution']:sales='reprice'
    else:sales='repeat-pilot'
    bought=bool(repurchase and repurchase>0)
    stages['day90']=checkpoint(90) or ('consider-hosting' if teams or bought else
                  'unknown' if teams is None or cohort is None or cohort<10 or (offer is not None and (repurchase is None or (paid and not closed))) else 'freeze-expansion')
    stages['offer']=sales
    return {'advisory':stages,'mutations':0}

def clean_env(home):
    env={k:v for k,v in os.environ.items() if k in {
        'PATH','LANG','LC_ALL','LC_CTYPE','LD_LIBRARY_PATH','SystemRoot','COMSPEC','PATHEXT','USERPROFILE','TMPDIR','TMP','TEMP'}}
    env.update(HOME=str(home),PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',PIP_NO_INDEX='1',
               npm_config_offline='true',npm_config_fund='false',npm_config_audit='false',
               npm_config_cache=str(home/'npm'),npm_config_update_notifier='false',
               HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',DO_NOT_TRACK='1',NO_COLOR='1',
               GIT_CONFIG_NOSYSTEM='1',GIT_TERMINAL_PROMPT='0')
    return env

def verify(args):
    import kit
    need(bool(args.sdk_python)==bool(args.sdk_node),'Supply both SDK paths')
    if not args.sdk_python and not args.core_only:raise ValueError('Give --sdk-python and --sdk-node or explicitly choose --core-only')
    need(not (args.core_only and args.sdk_python),'Choose full or core-only')
    with tempfile.TemporaryDirectory(prefix='offline review ') as td:
        folder=Path(td).resolve()
        env=clean_env(folder)
        def run(label,cmd,where=ROOT,timeout=300):
            result=subprocess.run(list(map(str,cmd)),cwd=where,env=env,stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT,timeout=timeout)
            if result.returncode:
                # Show only the failed operation. Logs may contain paths.
                raise RuntimeError(label+' failed. Run this check locally for details.')
            out=result.stdout.decode('utf8','replace')
            print('ok',label,flush=True)
            return out
        info={}
        py=sys.executable
        js=run('Node.js',['node','-v']).strip()
        need(int(js.lstrip('v').split('.')[0])>=22,'Use Node.js 22 or newer')
        info['node']=js
        info['python']=sys.version.split()[0]
        need(sys.version_info>=(3,11),'Use Python 3.11 or newer')
        info['inventory']=kit.check_root(ROOT)
        print('ok distribution files',info['inventory']['files'],flush=True)
        raw=run('shared unit tests',[py,'-B','-m','unittest','discover','-s','shared','-p','test_*.py'])
        n=re.search(r'Ran (\d+) tests?',raw)
        need(n and int(n.group(1))>=58 and 'skipped=' not in raw,'Some shared tests were not exercised')
        info['unit_tests']=int(n.group(1))
        for tool in ('score_routes.py','breadth.py','rank_replay.py','readout.py','test_readout.py','test_splice.py','build_report.py'):
            flags=['--check'] if tool=='build_report.py' else []
            run(tool,[py,'-IB',STUDY/tool,*flags])
        recount=json.loads(run('replay figures',[py,'-IB',STUDY/'replay.py','--json']))
        need(recount['example']['new_rank']==8 and recount['search']['valid']==92,'Missing C19 or input checks')
        info['replay']={arm:row['match'] for arm,row in recount['primary'].items()}
        audit=json.loads(run('API replays',[py,'-IB',STUDY/'readout.py','--json']))
        need(audit['source']=='third_party_compatible' and audit['positions']==1386 and audit['unique']==1382,
             'MCP study coverage changed')
        info['api_replay']={k:audit[k] for k in ('positions','unique','received')}
        replay=ROOT/'projects/A02/cross_retest.py'
        for opt,title in [([], 'expanded'),(['--original'], 'original')]:
            summary=json.loads(run('A02 '+title,[py,'-IB',replay,*opt]))
            n,m=(972,967) if not opt else (648,643)
            need((summary['planned'],summary['observed'],summary['common_blocks'])==(n,m,49),
                 'A02 cohort changed')
            info['a02_'+title]={'planned':n,'observed':m}
        check=folder/'replay.js'
        run('rebuild A02 browser records',[py,'-IB',replay,'--view',check])
        need(check.read_bytes()==(replay.parent/'cohort.js').read_bytes(),'A02 UI differs from replay')
        plan=json.loads(run('A02 full estimate',[py,'-B',ROOT/'projects/A02/api.py']))
        need(plan=={'planned':162,'network':False,'invocations':0},'Unexpected API plan')
        records=ROOT/'projects/A02/evidence/runs.jsonl'
        history=json.loads(run('A02 history',[py,'-IB',ROOT/'projects/A02/main.py','demo']))
        info['a02_history']=len(records.read_bytes().splitlines())
        need(info['a02_history']==648 and set(history)=={'native','shared'} and
             all(x['main']['tasks']==12 and x['holdout']['tasks']==6 for x in history.values()),
             'Incomplete A02 history')
        for study,extra in [('a02',[]),('a07',[]),('a07',['--schema'])]:
            cfg=json.loads(run('estimate '+study+' '+' '.join(extra),[py,'-B',HERE/'retest.py',study,*extra]))
            need(cfg['planned']==(9 if study=='a02' else 8),'Unexpected smoke-test budget')
        bridge=ROOT/'bridge'
        if (bridge/'prepare.py').is_file() and (ROOT/'projects/A09/contract.js').is_file():
            run('compare engines with source',[py,'-B','prepare.py','--check'],bridge)
        pkg=json.loads((bridge/'package.json').read_bytes())
        name=pkg['name']
        need(re.fullmatch('[a-z0-9-]+',name),'Unrecognized package name')
        # A checkout, a private development tree and a ZIP extraction have
        # different permission bits. Normalize an isolated copy, never the source.
        package_root=folder/'npm source'
        package_root.mkdir()
        for path,raw in kit.read_tree(ROOT).items():
            if not path.startswith('bridge/'):continue
            target=package_root/path.removeprefix('bridge/')
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as stream:stream.write(raw)
            target.chmod(0o755 if path==kit.BIN else 0o644)
        npm=['npm','pack','--ignore-scripts','--offline','--json','--pack-destination',folder]
        built=json.loads(run('npm pack',npm,package_root))[0]
        file=folder/built['filename']
        need(file.parent==folder,'Unexpected output')
        body=file.read_bytes()
        run('second pack',npm,package_root)
        need(body==file.read_bytes(),'Package is not reproducible')
        info['cli']=kit.check_npm(ROOT,body)
        candidate=ROOT/'bridge/dist'/file.name
        if candidate.is_file():
            need(not candidate.is_symlink(),'Unexpected CLI archive link')
            released=kit.check_npm(ROOT,candidate.read_bytes())
            info['local_archive_identical']=info['cli']==released
        prefix=folder/'new prefix'
        run('offline install',['npm','install','--prefix',prefix,'--global','--offline','--ignore-scripts',
                              '--no-audit','--no-fund',file],folder)
        exe=prefix/'bin/roamloop'
        installed=prefix/'lib/node_modules'/name
        tests=sorted(installed.glob('test/*.test.cjs'))
        need(len(tests)>=10,'Check package test files')
        raw=run('installed CLI tests',['node','--test','--test-reporter=spec',*tests],installed)
        passed=re.search(r'pass (\d+)',raw)
        need(passed and int(passed.group(1))>=94 and re.search(r'skipped 0',raw),'Bridge tests incomplete')
        info['bridge_tests']=int(passed.group(1))
        routes=json.loads(run('two-tool startup',[exe,'list','--group','route'],folder))['tools']
        need([t['name'] for t in routes]==['lookup_tool','tool_trial'],'Route mode changed')
        demo=installed/'examples/tools'
        change=json.loads(run('rehearse a change',[exe,'call','catalog_patch','--catalog',demo/'parcels.json',
                  '--input',demo/'change.json'],folder))
        need((change['before']['passed'],change['after']['passed'],change['regressed'])==(3,4,[]),'Unexpected parcel replay')
        run('withdraw and replay',['node','examples/people/run.cjs'],installed)
        if args.sdk_python:
            py_client=Path(args.sdk_python).absolute()
            node_dir=Path(args.sdk_node).resolve(strict=True)/'node_modules'
            need(node_dir.is_dir(),'Node SDK missing')
            sandbox=folder/'standard clients'
            sandbox.mkdir()
            (sandbox/'node_modules').symlink_to(node_dir,target_is_directory=True)
            shutil.copyfile(STUDY/'clients.mjs',sandbox/'clients.mjs')
            info['clients']=[]
            for label,cmd in [('Python MCP',[py_client,'-IB',STUDY/'clients.py',exe]),
                              ('TypeScript MCP SDK',['node','clients.mjs',exe])]:
                result=json.loads(run(label,cmd,sandbox))
                need(result['checked']==14 and result.get('route_calls')==5,'Not all operations exercised')
                info['clients'].append(result)
        else:info['clients']='skipped by --core-only'
        return info

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='action',required=True)
    p=sub.add_parser('review')
    p.add_argument('--input',type=Path,default=HERE/'review.example.json')
    p=sub.add_parser('verify')
    p.add_argument('--sdk-python',type=Path)
    p.add_argument('--sdk-node',type=Path)
    p.add_argument('--core-only',action='store_true')
    args=ap.parse_args()
    if args.action=='review':
        need(args.input.stat().st_size<=4096,'Only a small aggregate file is needed')
        result=review(json.loads(args.input.read_bytes(),object_pairs_hook=unique))
    else:
        result=verify(args)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,TimeoutError,subprocess.SubprocessError,OSError) as exc:
        raise SystemExit(str(exc)) from None
