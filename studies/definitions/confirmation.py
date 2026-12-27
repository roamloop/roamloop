"""Paired public-definition follow-up. This module never connects to an API."""
from __future__ import annotations
from pathlib import Path
from collections import Counter
import json
import frontier as f

HERE=Path(__file__).resolve().parent
FOUR=('claude-sonnet-5-6','gpt-5.4','gemini-3.1-pro-preview','deepseek-v4.1-flash-1214')
PAIRS=('gpt-4.1','gpt-5.4','claude-sonnet-4-6','claude-sonnet-5-6')
LONG=('gpt-5.4','deepseek-v4.1-flash-1214')
SUBSET=(('C04','en'),('C06','en'),('C12','zh'),('C15','zh'),('C18','en'),('C19','en'))
DECLINE=('Choose one tool from this catalog for the user if a suitable tool is present. '
         'If no tool can complete the request, return exactly {"no_match":true}. Otherwise, '+f.FORMAT)


def slates():
    path=HERE/'records/responses/search-forward.jsonl'
    records=[json.loads(t) for t in path.read_text(encoding='utf8').splitlines()[1:]]
    result={(r['case'],r['lang']):r['slate'] for r in records}
    if len(records)!=48 or len(result)!=48:raise ValueError('Review search records')
    return result

def extra(views):
    choices=slates()
    tools={r['name']:r for r in views['full']}
    absent=[k for k,v in choices.items() if f.TASKS[k[0]][2] not in v and len(v)==3]
    if len(absent)!=9 or choices['C19','en']!=['set_workbook_settings','delete_image','delete_sheet']:
        raise ValueError('Unexpected list')
    def make(case,lang,mode,names,can_decline=False):
        en,zh,name,goal=f.TASKS[case]
        catalog=[tools[t] for t in names] if mode not in ('all205','trim205') else views[{'all205':'full','trim205':'trim'}[mode]]
        task={'en':en,'zh':zh}[lang]
        messages=f.messages(catalog,task)
        if can_decline:messages[0]['content']=DECLINE+'\n'+f.dense(catalog)
        return dict(label=f'confirmation-v1/{case}/{lang}/{mode}',seed=0,limit=144,messages=messages,
                    meta=dict(case=case,lang=lang,arm=mode,target=name,required=goal,
                              defaults=f.defaults(tools[name]['inputSchema']),offered=name in names,
                              options=None if len(names)>3 else names))
    primary=[]
    for i,(case,lang) in enumerate(absent):
        names=choices[case,lang]
        paired=names.copy()
        paired[i%3]=f.TASKS[case][2]
        for mode,opts,skip in [('missing',names,False),('choice',names,True),('present',paired,False),('choice_present',paired,True)]:
            primary.append(make(case,lang,mode,opts,skip))
    long=[]
    for mode in ('all205','trim205','fixed3'):
        for case,lang in SUBSET:
            names=list(tools) if mode!='fixed3' else choices[case,lang]
            j=make(case,lang,mode,names)
            if mode=='fixed3' and (case,lang) in absent:
                j['label']=f'confirmation-v1/{case}/{lang}/missing'
            long.append(j)
    return primary,long

def job_key(j):
    return (j['meta']['case'],j['meta']['lang'],j['meta']['arm'])


# Second catalogue reader changed before any long calls were sent. The proxy's
# original 36 DeepSeek rows remain in the release, including all truncations.
LONG_RUN=('gpt-5.4','gpt-5.4-mini')
def relay_controls(primary):
    """Supplement only. Both single-message arms keep the two original texts."""
    result=[]
    for i,j in enumerate(primary):
        assert [t['role'] for t in j['messages']]==['system','user']
        for limit in ((144,512) if i%2==0 else (512,144)):
            result.append({**j,'label':j['label']+'/single-'+str(limit),'limit':limit,
                           'messages':[dict(role='user',content='\n\n'.join(t['content'] for t in j['messages']))]})
    return result


def opt_out(raw):
    try:
        obj=json.loads(raw,object_pairs_hook=f.pairs)
    except (ValueError,TypeError,RecursionError):
        return False
    return type(obj) is dict and set(obj)=={'no_match'} and obj['no_match'] is True

def named(j):
    m=j['meta']
    return m['arm']+('/'+str(j['limit']) if '/single-' in j['label'] else '')

def panel(capture,kind):
    """Batch entry point used by shared/retest.py. Only read pinned captures."""
    if kind not in ('trap','long','relay'):raise ValueError('Unknown panel')
    short,long=extra(f.load(capture))
    return {'trap':short,'long':long,'relay':relay_controls(short)}[kind]

def score(jobs,rows):
    """The live preview checks the named target, not the upstream server."""
    inputs={j['label']:j for j in jobs}
    out={}
    for row in rows:
        j=inputs[row['label']]
        meta=j['meta']
        arm=out.setdefault(named(j),dict(attempts=0,reached_target=0,task_match=0,no_match=0,
                                          outside_list=0,truncated=0,non_call=0))
        arm['attempts']+=1
        arm['truncated']+=int(row['status']=='limit')
        raw=row.get('response') if row['status']=='ok' else None
        a=f.parse(raw)
        if opt_out(raw):
            arm['no_match']+=1
        elif not a:
            arm['non_call']+=1
        elif meta['options'] is not None and a['name'] not in meta['options']:
            arm['outside_list']+=1
        elif meta['offered'] and a['name']==meta['target']:
            arm['reached_target']+=1
            arm['task_match']+=int(f.matches(a,meta['target'],meta['required'],meta['defaults']))
    return out


# Added only after reading the first four routes. Identifiers are requests to
# the same compatible endpoint. These strings do not certify an upstream.
ADDITIONS=('gpt-6.3-astra','gemini-4-neon','claude-opus-5-6')
OBSERVED=FOUR+ADDITIONS
CATALOG_RUN=LONG_RUN+(ADDITIONS[0],)
