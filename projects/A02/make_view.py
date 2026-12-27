"""Rebuild the offline reader. Only the two bundled self-authored journals."""
from pathlib import Path
from with_table import m,evaluate
from transpose import compare
from mask_rows import score

def render():
    m.verify()
    templates=m.tasks(m.BASE/'tasks.json')
    raw=m.BASE/'evidence'
    a=m.summary(m.iter_records(raw/'runs.jsonl'),templates)
    tab=evaluate(raw/'table.jsonl',templates)
    mutation=compare(tab)
    m.fail(a['source']==tab['source']=='local_weights' and len(a['records'])==648 and len(tab['records'])==162,'Unexpected data')
    shape=score(raw/'shape.jsonl')
    m.fail(shape['source']==a['source'] and shape['model']==tab['model'],'Snapshot mismatch')
    hashes=[m.sha(p)for p in (raw/'runs.jsonl',raw/'table.jsonl',raw/'shape.jsonl')]
    obj=dict(base=a,companion=tab,changes=mutation,shape=shape,guide=m.read(m.BASE/'SKILL.md'),short=m.read(m.BASE/'short.md'),digests=hashes)
    safe=m.compact(obj).replace('<',r'\u003c').replace(chr(0x2028),r'\u2028').replace(chr(0x2029),r'\u2029')
    return 'window.A02_DATA = '+safe+';\n'

if __name__=='__main__':(m.BASE/'data.js').write_text(render(),encoding='utf8')
