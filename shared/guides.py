"""Self-contained reading guides with compact, runnable source downloads."""
from html import escape
from pathlib import Path
from io import BytesIO
import base64
from zipfile import ZipInfo,ZipFile,ZIP_DEFLATED

def archive(files):
    stream=BytesIO()
    with ZipFile(stream,'w')as out:
        for rel,value in sorted(files.items()):
            info=ZipInfo(rel,date_time=(2026,12,26,0,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            out.writestr(info, value, compress_type=ZIP_DEFLATED,compresslevel=9)
    return stream.getvalue()

DATA={
'A02':dict(title=['六个型号复测同一份指南','One guide, six model IDs'],
    intro=['先看 GPT 三组的 36 次主测，再到「4B · 工具」打开 D08。40 件货，第二家每件 12 分，运费 20 分。两条查询都报 500 分。把第一家的运费改成 17 分，它们仍报 500 分。','Compare the three GPT runs on 36 attempts each, then open D08 under 4B · Tools. Vendor V2 charges 12 cents each for 40 units and 20 for shipping. Both queries report 500. Change V1 shipping to 17 cents. The queries still report 500.'],
    note=['离线包提供记录和判分程序。先用 cross_retest.py 核对兼容接口的记录，再检查本地 4B 的查询。无需权重或密钥。','The archive includes recorded outputs and scoring code. Run cross_retest.py to check the compatible API records. Then inspect which local 4B queries repeat the original prices. No weights or API key needed.'],
    more=['查看全部 18 道题','Open all 18 tasks'],data='tasks.json',
    cmd='cd projects/A02\npython3 -m unittest -q\npython3 cross_retest.py\npython3 cross_retest.py --original\npython3 main.py score --records evidence/runs.jsonl --export report.json\npython3 with_table.py --score evidence/table.jsonl\npython3 transpose.py\npython3 mask_rows.py --score evidence/shape.jsonl',
    files='main.py api.py make_view.py with_table.py transpose.py mask_rows.py test_main.py test_delivery.py tasks.json SKILL.md short.md DESIGN.md SECOND.md THIRD.md frozen.json second-frozen.sha256 third-frozen.sha256 evidence/runs.jsonl evidence/table.jsonl evidence/shape.jsonl cross_retest.py cross.jsonl test_cross.py CROSS.md CROSS.en.md',
    extras='shared/model_port.py shared/experiments.py shared/evidence.py shared/test_transport.py'),
'C01':dict(title=['核对第 15 单','Trace job 15'],
    intro=['第 15 单有两页。乙方按栏读对了第一页，第二页的编号却要按行配对。下载对照包，看看一次试用怎样改变了后面的选择。','Job 15 has two pages. B gets the first right by reading down the columns. The second page needs row pairs. Trace how that sample changes the final choice.'],
    note=['先看相同任务换策略，再看每组四份的原始分配。前两条脚本只需 Node.js 20 或更新版本。最后一步用 Python 3.11 以上核账。','Replay identical jobs, then check assignments within each block. Use Node.js 20 or later for both comparisons. The receipt check uses Python 3.11 or later.'],
    more=['查看模拟账单','Open simulated receipts'],data='evidence/receipts.json',
    cmd='cd projects/C01\nnode compare.cjs --paired\nnode compare.cjs --blocked\npython3 reconcile.py',
    files='policy.js compare.cjs ledger.py reconcile.py samples/manifest.json evidence/batch.json evidence/results.json evidence/receipts.json evidence/batch.js',
    extras='shared/evidence.py')
}

def create(project, read):
    d=DATA[project]
    names=['LICENSE','NOTICE']+['projects/'+project+'/'+r for r in d['files'].split()]+d['extras'].split()
    payload={rel:read(rel)for rel in names}
    payload['README.md']=('# '+d['title'][0]+' / '+d['title'][1]+'\n\n'+'\n\n'.join(d['note'])+'\n\n```sh\n'+d['cmd']+'\n```\n').encode()
    zipped=archive(payload)
    out={'replay.zip':zipped}
    for en in (0,1):
        name='guide.en.html'if en else 'guide.html'
        say=lambda zh,english:(zh,english)[en]
        title=escape(d['title'][en]);text=escape(d['intro'][en]);note=escape(d['note'][en])
        document=f"""<!doctype html><html lang="{say('zh-CN','en')}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self' file:; script-src 'self' file:; base-uri 'none'">
<title>{title}</title><link rel="stylesheet" href="../../reader.css"><script defer src="../../download.js"></script></head>
<body><main><a href="{say('index.html','en.html')}">← {say('回到工具','Back to the tool')}</a>
<h1>{title}</h1><p>{text}</p><a href="{d['data']}">{d['more'][en]} ↗</a>
<h2>{say('用原始结果复跑','Run the saved trials')}</h2><p>{note}</p>
<a class="download" download="replay.zip" href="replay.zip" data-content="{base64.b64encode(zipped).decode()}">{say('下载程序和数据','Download code and data')} ↓</a>
<p>{say('解压后，从解压目录运行','After extracting, run these commands from the extracted folder')}</p><pre><code>{escape(d['cmd'])}</code></pre></main></body></html>"""
        out[name]=document.encode()
    return out
