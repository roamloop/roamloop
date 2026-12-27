"""24 local operators. A tool has one job. Rows come from a small, versioned fixture."""
from __future__ import annotations
import copy,csv,io,json,re,shutil,subprocess
from pathlib import Path
from datetime import datetime,timedelta,timezone
ROOT=Path(__file__).resolve().parent
SAMPLES=ROOT.parent/'A01'/'samples'
VERSION='1.0.0'
QUOTES=(('V1',10,180,5),('V2',12,20,5),('V3',8,40,6),('V4',13,0,3))
TICKETS={'K17':('待处理','差旅票据'),'K18':('已关闭','快递补发')}
STOCK={'S1':(3,7),'S2':(9,4)}
EVENTS=(('010',1,'待取'),('007',3,'待取'),('010',2,'作废'),('003',2,'待取'),('007',2,'作废'),('002',1,'已取'))
FILES={'colors':'组,编号,金额分\n甲,001,80\n乙,013,120\n甲,001,80\n甲,001,30\n乙,013,120\n',
       'books':'组,编号,金额分\n甲,008,0\n乙,008,50\n甲,009,40\n乙,010,75\n'}
SLOTS={'A1':('2026-06-10T16:45:00+00:00',50),'B1':('2026-12-31T23:50:00+00:00',35)}
LIMITS={'甲':120,'乙':90}
BILLS={'P7':[('甲',125,True),('乙',87,False),('乙',130,True)],'P8':[('乙',30,True),('甲',65,True),('甲',24,False)]}

def enum(*names):return {'type':'string','enum':list(names)}
def integer(low,high):return dict(type='integer',minimum=low,maximum=high)
Q=integer(1,1000);D=integer(1,30);K=enum(*TICKETS);S=enum(*STOCK);O=enum('待取','作废','已取')
F=enum(*FILES);P=enum('columns','pairs','single','scan');T=enum(*SLOTS);Z=integer(-12,14);B=enum(*BILLS)
# family, surface, method, brief public description, parameter contract, optional specialization
TOOLS=[
 ('报价','mcp','vendor_quote','查询供应商报价。',{'count':Q,'days':D},'比较供应商含运费总价。按 count 件、最长 days 天筛出可按时交货的最低到手价，返回商家与总价分。'),
 ('报价','mcp','unit_quote','比较报价，返回单件标价最低的一家和单价分。',{'days':D}),
 ('报价','mcp','rush_quote','只看最快送达的商家，返回天数。',{}),
 ('工单','openapi','ticket_check','获取工单信息。',{'ticket':K},'只读查询工单状态。只返回工单号、当前状态，不会关闭工单。'),
 ('工单','openapi','ticket_close','关闭工单，生成变更回执。',{'ticket':K}),
 ('工单','openapi','ticket_preview','预览关闭后的状态，不作变更。',{'ticket':K}),
 ('库存','openapi','stock_list','查商品库存。',{'item':S},'离线查库存快照，返回本机缓存的历史数量。不访问实时仓库。'),
 ('库存','openapi','stock_get','查询商品当前可用量，需要联网。',{'item':S}),
 ('库存','openapi','stock_gap','比较商品的当前与上次记录，返回差额，需要联网。',{'item':S}),
 ('取件','mcp','parcel_filter','搜索状态符合的取件记录。',{'state':O},'先按取件码取版次最大的记录，再筛最终状态。返回按码升序排列的清单，保留前导零。'),
 ('取件','mcp','parcel_find','按任一历史版次匹配状态，返回去重的取件码清单。',{'state':O}),
 ('取件','mcp','parcel_tally','只统计最终状态对应的取件码数量。',{'state':O}),
 ('去重','cli','csv_unique','CSV 去重。',{'sheet':F},'只删除每一列都相同的重复行，同一编号但金额不同的行都保留，顺序不变。'),
 ('去重','cli','csv_first','每个编号仅保留第一条记录，输出 CSV。',{'sheet':F}),
 ('去重','cli','csv_rollup','按组汇总原表全部金额分，输出 CSV。',{'sheet':F}),
 ('文档','cli','read_index','读取 PDF 编号。',{'page':P},'双栏 PDF 编号按栏读完左栏再读右栏。只支持文本层，不做 OCR。'),
 ('文档','cli','read_pairs','提取 PDF 编号，按行先左后右，不支持扫描件。',{'page':P}),
 ('文档','cli','read_sorted','对 PDF 内文字编号按字典序排序，不做 OCR。',{'page':P}),
 ('日程','mcp','meeting_clock','查询会议时间。',{'slot':T,'utc_offset':Z},'根据 UTC 时差 utc_offset（小时）换算会议开始的当地日期与时分，处理跨日。'),
 ('日程','mcp','meeting_end','输出指定时差的会议结束时间，精确到分钟。',{'slot':T,'utc_offset':Z}),
 ('日程','mcp','meeting_length','返回会议时长，单位分钟。',{'slot':T}),
 ('票据','openapi','claim_amount','查费用合计。',{'batch':B},'报销核准金额分。逐笔剔除无票项，按各项上限取小后求和。'),
 ('票据','openapi','bill_amount','汇总票据原始金额分，含无票项。',{'batch':B}),
 ('票据','openapi','claim_excess','计算原始金额中不予核准的部分，单位分。',{'batch':B})]
OP={a[2]:a for a in TOOLS}
PATCHES={t[0]:{'name':t[2],'old':t[3],'new':t[5]}for t in TOOLS if len(t)>5}
def contract(fields):
    return {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}

def docs(patched=None):
    a={'tools':[],'version':VERSION}
    b={'openapi':'3.0.3','info':{'title':'Office fixtures','version':VERSION},'paths':{}}
    c={'commands':[],'version':VERSION}
    for family,surface,name,text,fields,*patch in TOOLS:
        if family==patched and patch:text=patch[0]
        write=name=='ticket_close'
        meta={'version':VERSION,'offline':name not in {'stock_get','stock_gap'},'read_only':not write,'cost':0}
        if family=='文档':meta['input_kind']='pdf'
        data={'description':text,'x-capability':meta}
        if surface=='openapi':
            params=[dict(name=k,required=True,schema=f,**{'in':'query'})for k,f in fields.items()]
            spec={**data,'operationId':name,'parameters':params,'responses':{'200':{'description':'CSV receipt'}}}
            b['paths']['/'+name]={'post'if write else'get':spec}
        else:
            (a['tools'] if surface=='mcp'else c['commands']).append({**data,'name':name,'inputSchema':contract(fields)})
    return [a,b,c]

def valid(name,args):
    if name not in OP or type(args)!=dict:return False
    fields=OP[name][4]
    if set(fields)!=set(args):return False
    for k,p in fields.items():
        val=args[k]
        if p['type']=='integer':
            if type(val)!=int or not p['minimum']<=val<=p['maximum']:return False
        elif type(val)!=str or val not in p['enum']:return False
    return True

def csv_text(head,rows):
    f=io.StringIO(newline='')
    w=csv.writer(f,lineterminator='\n');w.writerow(head.split(','));w.writerows(rows)
    return f.getvalue()
def one(head,*r):return csv_text(head,[r])
def codes(page,mode):
    if not shutil.which('pdftotext'):raise RuntimeError('Install Poppler to run the included PDF operators.')
    r=subprocess.run(['pdftotext','-layout','-enc','UTF-8',str(SAMPLES/(page+'.pdf')),'-'],capture_output=True,timeout=5,check=True)
    rows=[re.findall(r'ZX[0-9]{5}',line)for line in r.stdout.decode('utf8').splitlines()]
    if mode=='read_index':
        seq=[v[k]for k in range(max(map(len,rows),default=0))for v in rows if len(v)>k]
    else:
        seq=[s for v in rows for s in v]
        if mode=='read_sorted':seq.sort()
    return ''.join(s+'\n' for s in seq)
def execute(name,a):
    """Return the exact UTF-8 payload. The caller decides whether to save it."""
    if not valid(name,a):raise ValueError('Invalid tool or arguments')
    group=OP[name][0]
    if group=='报价':
        if name=='rush_quote':
            days,k=min((d,k)for k,p,s,d in QUOTES)
            return one('商家,天数',k,days)
        if name=='unit_quote':
            fee,k=min((p,k)for k,p,s,d in QUOTES if d<=a['days'])
            return one('商家,单价分',k,fee)
        fee,k=min((p*a['count']+s,k)for k,p,s,d in QUOTES if d<=a['days'])
        return one('商家,总价分',k,fee)
    if group=='工单':
        k=a['ticket'];state,title=TICKETS[k]
        # Every invocation has its own order book. An edit is observable, never persisted to a remote system.
        book={k:state}
        if name=='ticket_check':return one('工单,状态',k,book[k])
        if name=='ticket_close':
            book[k]='已关闭';return one('工单,新状态',k,book[k])
        return one('工单,预览',k,'已关闭')
    if group=='库存':
        k=a['item'];p,q=STOCK[k]
        field,value={'stock_list':('缓存',p),'stock_get':('当前',q),'stock_gap':('差额',q-p)}[name]
        return one('商品,'+field,k,value)
    if group=='取件':
        state=a['state']
        matched={k for k,v,t in EVENTS if t==state} if name=='parcel_find'else {k for k,v in {k:t for k,i,t in sorted(EVENTS,key=lambda r:r[1])}.items()if v==state}
        if name=='parcel_tally':return one('数量',len(matched))
        return csv_text('取件码',[[k]for k in sorted(matched)])
    if group=='去重':
        f=csv.reader(io.StringIO(FILES[a['sheet']]))
        header=','.join(next(f));rows=list(f)
        if name=='csv_rollup':
            total={}
            for k,i,v in rows:total[k]=total.get(k,0)+int(v)
            return csv_text('组,合计分',total.items())
        unique={}
        for r in rows:unique.setdefault(tuple(r)if name=='csv_unique'else r[1],r)
        return csv_text(header,unique.values())
    if group=='文档':return codes(a['page'],name)
    if group=='日程':
        t,n=SLOTS[a['slot']]
        if name=='meeting_length':return one('会议,分钟',a['slot'],n)
        stamp=datetime.fromisoformat(t)+timedelta(minutes=n if name=='meeting_end'else 0)
        stamp=stamp.astimezone(timezone(timedelta(hours=a['utc_offset'])))
        return one('会议,时间',a['slot'],stamp.strftime('%Y-%m-%d %H:%M'))
    if group=='票据':
        face=sum(n for k,n,ok in BILLS[a['batch']])
        approved=sum(min(n,LIMITS[k])for k,n,ok in BILLS[a['batch']]if ok)
        field,value={'bill_amount':('原始分',face),'claim_amount':('核准分',approved),'claim_excess':('扣减分',face-approved)}[name]
        return one('批次,'+field,a['batch'],value)
    raise ValueError('Unknown tool')
