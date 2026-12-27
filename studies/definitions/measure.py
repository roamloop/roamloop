"""Count exact o200k tokens, replay input checks and verify single-rule counterexamples."""
from __future__ import annotations
import argparse, collections, copy, csv, io, json, os, statistics, subprocess, sys
from pathlib import Path
from importlib.metadata import version
from jsonschema import Draft202012Validator
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from frontier import load,sha,dense,SOURCES,CASES
VOCAB='fb374d419588a4632f3f557e76b4b70aebbca790'
CHECKSUM='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
def encoder(cache):
    import tiktoken
    cached=cache.resolve()/VOCAB
    if not cached.is_file() or sha(cached.read_bytes())!=CHECKSUM:
        raise ValueError('Provide an existing, pinned o200k_base tokenizer cache. See REPLAY.md.')
    os.environ['TIKTOKEN_CACHE_DIR']=str(cache.resolve())
    enc=tiktoken.get_encoding('o200k_base')
    return lambda x:len(enc.encode_ordinary(dense(x)))
def delete_rule(schema,pointer):
    reduced=copy.deepcopy(schema)
    path=[s.replace('~1','/').replace('~0','~') for s in pointer[1:].split('/')]
    target=reduced
    for part in path[:-1]:target=target[part]
    del target[path[-1]]
    return reduced
def assert_witness(schema,ex):
    request=ex['request']
    if Draft202012Validator(schema).is_valid(request):raise ValueError('Missing original rejection')
    reduced=delete_rule(schema,ex['erase'])
    if not Draft202012Validator(reduced).is_valid(request):raise ValueError('Missing single-key flip')
def lexical(rows):
    return {k:sum(bool(condition(r)) for r in rows) for k,condition in {
      'n':lambda r:True,'unique_first':lambda r:r['ranked']==1 and r['ties']==1,
      'top3':lambda r:r['expected'] in r['top'][:3],'top5':lambda r:r['expected'] in r['top']}.items()}
def run(folder,cache,out):
    v=load(folder)
    count=encoder(cache)
    audit=json.loads(subprocess.check_output(['node',str(HERE/'tables.cjs'),'audit',str(folder)],timeout=60))
    sources=json.loads(SOURCES.read_bytes())
    names=[t['name'] for t in v['full']]
    by={x['name']:x for x in v['full']}
    info={s['key']:s for s in sources}
    if len(names)!=205 or len(set(names))!=205 or list(info)!=list(v['index']):raise ValueError('Unexpected catalog')
    stats={'encoding':'o200k_base','tiktoken':version('tiktoken'),
         'servers':len(sources),'tools':len(names),'full':count(v['full']),'trim':count(v['trim']),
         'index':count(v['index']),'bytes':[len(dense(v[k]).encode()) for k in ('full','trim','index')],
         'per_server':{},'protocols':dict(collections.Counter(s['protocol'] for s in sources))}
    if v['full']==v['trim']:raise ValueError('No projection')
    for key,group in v['index'].items():
        t=[j for j,r in enumerate(audit['rows']) if r['source']==key]
        for j in t:
            if audit['rows'][j]['name']!=names[j] or v['trim'][j]['name']!=names[j]:raise ValueError('Wrong association')
        row={'count':len(t),'version':info[key]['version'],'index':count({key:group}),
            'full':count([v['full'][j] for j in t]),'trim':count([v['trim'][j] for j in t]),
            'wire_tools':count(json.loads((folder/(key+'.json')).read_bytes())['tools'])}
        for sub in ('phase1','phase2','example'):
            row[sub]=sum(bool(audit['rows'][j][sub]) for j in t)
        row['affected']=sum(bool(audit['rows'][j]['removed']) for j in t)
        row['erased']=sum(len(audit['rows'][j]['removed']) for j in t)
        row['witness_tools']=sum(bool(audit['rows'][j]['examples']) for j in t)
        stats['per_server'][key]=row
    for key in ['phase1','phase2','example','affected','erased','witness_tools']:
        stats[key]=sum(s[key] for s in stats['per_server'].values())
    costs=[count(x) for x in v['full']]
    stats['one_full']={'min':min(costs),'median':statistics.median(costs),'max':max(costs)}
    csvout=io.StringIO()
    csvwrite=csv.writer(csvout,delimiter='\t',lineterminator='\n')
    csvwrite.writerow('source name phase1_card phase2_input full_tokens trimmed_tokens removed_defs flips'.split())
    flips=collections.Counter()
    found=collections.defaultdict(set)
    witnesses=[]
    for j,row in enumerate(audit['rows']):
        c=row['examples']
        csvwrite.writerow([row['source'],row['name'],int(row['phase1']),int(row['phase2']),
            costs[j],count(v['trim'][j]),len(row['removed']),len(c)])
        for x in c:
            if not x['afterErasure'] or x['original']:raise ValueError('Not a witness')
            assert_witness(by[row['name']]['inputSchema'],x)
            assert_witness(v['trim'][j]['inputSchema'],x)
            flips[x['keyword']]+=1
            found[x['keyword']].add(row['id'])
            # Numeric counts, names and paths only. Generate the full probes from pinned tools/list.
            witnesses.append([row['source'],row['name'],x['erase'],sha(dense(x['request']).encode())[:16]])
    stats['flips']=dict(flips)
    stats['tools_by_rule']={k:len(x) for k,x in found.items()}
    stats['trials']=sum(flips.values())
    stats['audit']={k:audit['audit'][k] for k in ('sha256','partial','review')}
    stats['routes']={lang:lexical([r for r in audit['rankings']if r['lang']==lang])for lang in ('en','zh')}
    stats['description_edits']={k:sum(len(p[k]) for p in audit['patches']) for k in ('improved','regressed')}
    stats['description_edits'].update({k:sum(p[k]['passed'] for p in audit['patches']) for k in ('before','after')})
    stats['description_edits']['n']=sum(p['before']['total']for p in audit['patches'])
    stats['task_digest']=sha((HERE/'cases.json').read_bytes())
    stats['views_digest']=sha(dense(v).encode())
    stats['files_digest']=sha(dense(witnesses).encode())
    out.mkdir(exist_ok=True,parents=True)
    for name,data in [('overview',stats),('routing',{'rows':audit['rankings'],'edits':audit['patches']})]:
        (out/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+'\n','utf8')
    (out/'tools.tsv').write_text(csvout.getvalue(),'utf8')
    (out/'changes.tsv').write_text('source\tname\trule_removed\trequest_fingerprint\n'+''.join('\t'.join(w)+'\n' for w in witnesses),'utf8')
    print(dense({k:x for k,x in stats.items() if k not in ['per_server','audit'] and not k.endswith('digest')}))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('capture','encoding-cache','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    run(a.capture,a.encoding_cache,a.output)
