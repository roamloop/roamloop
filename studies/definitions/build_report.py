"""Build one bilingual, offline report. No customer catalog is embedded."""
from __future__ import annotations
import argparse, base64, csv, hashlib, html, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BRIDGE=ROOT/'bridge'
T=HERE/'report'
sys.path.insert(0,str(HERE))
from score_routes import (RECORDS, KEYS, ARMS, ORDERS, read_journals, evaluate, require, sha, dense,
                          from_json, grade, aid, answered)
from breadth import score, expand
import readout, confirmation

def script(expression):
    # A classic inline script must never contain user-controlled HTML end tags.
    return dense(dense(expression)).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')

def data():
    def get(k):return from_json((RECORDS/(k+'.json')).read_bytes())
    overview=get('overview')
    scores=get('scores')
    meta,cm,logs=read_journals(RECORDS/'responses')
    computed, by_arm=evaluate(meta,cm,logs,get('input_checks'))
    for key,row in computed.items():
        require(scores[key]==row,'Scores changed. Review the report before publishing.')
    require(all(sha((RECORDS/'responses'/(k+'.jsonl')).read_bytes())==h for k,h in scores['journals'].items()),
            'Unexpected response log')
    require([scores['by_arm'][k]['match'] for k in ARMS]==[59,69,37,62,64] and
            (overview['full'],overview['trim'],overview['index'])==(55173,42962,869),'Review new totals before regenerating copy')
    more=score(RECORDS/'breadth')
    extra=expand(RECORDS/'breadth',meta,logs)
    ref=get('breadth/checks')
    by_arm['ten']=[grade('search',o,r,ref) for o in ORDERS for r in extra['search-'+o]]
    logs.update({k.replace('search-','ten-'):v for k,v in extra.items()})
    frames={}
    for arm in [*ARMS,'ten']:
        checks=ref if arm=='ten' else get('input_checks')
        frames[arm]=[]
        for i,row in enumerate(by_arm[arm]):
            source=logs[arm+'-'+row['order']][i%len(KEYS)]
            require((source['case'],source['lang'])==(row['case'],row['lang']), 'Mismatched question')
            ans=answered(source)
            status=checks['verdicts'][aid(ans)] if ans else None
            frames[arm].append([row['status'],row['in'],row['out'],row['reused'],
               [r['response'] for r in source['steps']],source['slate'],row['limit'],source['recorded'],status])
    labels=from_json((ROOT/'shared/release-settings.json').read_bytes())
    records=readout.load()
    compatible={'rows':records,'stats':readout.report(records),'instruction':confirmation.DECLINE}
    return {'compatible':compatible,'brand':[labels['zh'],labels['en']],'trials':frames,'cases':from_json((HERE/'cases.json').read_bytes()),
            'overview':overview,'followup':more,'totals':scores['by_arm'],'sources':get('sources'),
            'example':from_json((BRIDGE/'examples/tools/parcels.json').read_bytes()),
            'tools':list(csv.DictReader((RECORDS/'tools.tsv').read_text().splitlines(),delimiter='\t'))}

def bundle():
    reader=(BRIDGE/'engine/B01/base.js').read_text()
    reader=reader[reader.index('function readJSON('):reader.index('if (typeof module')].strip()
    assert reader.endswith('}')
    files={
      './validate.cjs':'src/validate.cjs',
      './contract.js':'engine/A09/contract.js',
      './projection.cjs':'src/projection.cjs',
      './witness.cjs':'src/witness.cjs'}
    libs=['const byte = text=>new TextEncoder().encode(text).length;',
          'const lib=Object.create(null), require=k=>lib[k], Buffer={byteLength:byte};',reader]
    for key,file in files.items():
        source=(BRIDGE/file).read_text()
        libs.append('(function(module){\n'+source+'\n})(lib["module"]={exports:{}});')
        libs.append('lib["'+key+'"]=lib.module.exports;')
        if key=='./contract.js':
            libs.append('lib["./catalog.cjs"]={contract:lib["./contract.js"]};')
    code='\n'.join(libs)
    js='"use strict";\n(()=>{\nconst DATA=JSON.parse('+script(data())+');\n'+code+'\n'
    js+=(T/'main.js').read_text()+'\n'+(T/'compatible.js').read_text()+'\n'+(T/'check.js').read_text()+'\n})();'
    require('</script' not in js.lower(),'Embedded script contains a close tag.')
    h=base64.b64encode(hashlib.sha256(js.encode()).digest()).decode()
    page=(T/'shell.html').read_text()
    for marker,replacement in [('%%HASH%%',h),('%%COMPATIBLE%%',(T/'compatible.html').read_text()),
                               ('%%CSS%%',(T/'screen.css').read_text()+'\n'+(T/'compatible.css').read_text()),('%%JS%%',js)]:
        require(page.count(marker)==1,'Ambiguous placeholder')
        page=page.replace(marker,replacement)
    return page.encode()

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--output',type=Path,default=HERE/'report.html')
    a=ap.parse_args()
    raw=bundle()
    if a.check:
        require(raw==a.output.read_bytes(),'Rebuild report.html')
    else:
        a.output.write_bytes(raw)
    print(len(raw),sha(raw))
