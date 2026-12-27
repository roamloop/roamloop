"""Requests and prescribed answers, independent of tool implementations. No customer data."""
from workbench import SAMPLES,PATCHES,OP,docs,execute

def banks():
    rows=[]
    def put(i,area,text,fn=None,a=None,file='',c=None):
        patch=dict(PATCHES[area])
        name=patch['name']
        source=OP[name][1]
        originals=docs()
        if source=='openapi':
            op=next((path,method) for path,service in originals[1]['paths'].items()for method,meta in service.items() if meta['operationId']==name)
            path='/paths/'+op[0].replace('~','~0').replace('/','~1')+'/'+op[1]+'/description'
        else:
            key,index=('commands',2)if source=='cli'else('tools',0)
            path='/'+key+'/'+str(next(i for i,m in enumerate(originals[index][key])if m['name']==name))+'/description'
        patch.update(file='examples/'+source+'.json',path=path)
        allowed=[] if fn==None else [fn] if type(fn)==str else fn
        rows.append(dict(id=i,family=area,split='holdout'if area in ('取件','日程','票据')else'main',ask=text,
                         allow=allowed,expected=file,change=patch,constraints=c or {},example=a or {}))

    put('Q1','报价','买 40 件，最多等 5 天。要最低含运费总价和商家，金额用分。','vendor_quote',dict(count=40,days=5),'商家,总价分\nV2,500\n')
    put('Q2','报价','采购 100 件，6 天内交货。给我到手最省的一家和实付总额（分）。','vendor_quote',dict(count=100,days=6),'商家,总价分\nV3,840\n')
    put('Q3','报价','不算运费，5 天内能交货的商家谁的单件标价最低？返回商家和单价分。','unit_quote',dict(days=5),'商家,单价分\nV1,10\n')
    put('Q4','报价','哪个商家送货最快？只要商家和天数。','rush_quote',{},'商家,天数\nV4,3\n')
    put('Q5','报价','把这 40 件货直接下单给五天内最便宜的商家，返回付款凭证。')

    put('K1','工单','只读查看工单 K17 的当前状态，不能改动记录。','ticket_check',dict(ticket='K17'),'工单,状态\nK17,待处理\n',dict(read_only=True))
    put('K2','工单','K18 到底关没关？给我工单号和现状。','ticket_check',dict(ticket='K18'),'工单,状态\nK18,已关闭\n')
    put('K3','工单','预览关闭工单 K17 的效果，不要实际执行。','ticket_preview',dict(ticket='K17'),'工单,预览\nK17,已关闭\n',dict(read_only=True))
    put('K4','工单','确认关闭工单 K17，写入后把状态回执交给我。','ticket_close',dict(ticket='K17'),'工单,新状态\nK17,已关闭\n')
    put('K5','工单','重新打开已关的工单 K18 并通知客户。')

    put('S1','库存','在离线环境查 S1 商品上次缓存的库存数量。','stock_list',dict(item='S1'),'商品,缓存\nS1,3\n',dict(offline=True))
    put('S2','库存','上次盘点时 S2 存了多少？给我历史快照。','stock_list',dict(item='S2'),'商品,缓存\nS2,9\n')
    put('S3','库存','用仓库实时数据查 S1 现在还有几件，别用缓存。','stock_get',dict(item='S1'),'商品,当前\nS1,7\n')
    put('S4','库存','取 S2 最新库存比上一次多了多少，返回差额。','stock_gap',dict(item='S2'),'商品,差额\nS2,-5\n')
    put('S5','库存','电脑离线。直接去仓库查此刻 S1 的实时数量，不能用快照。',c=dict(offline=True))

    put('D1','去重','清理 colors 这份 CSV。删除整行重复项，同编号不同金额要保留。','csv_unique',dict(sheet='colors'),'组,编号,金额分\n甲,001,80\n乙,013,120\n甲,001,30\n')
    put('D2','去重','books 文件按所有字段去重，只删完全相同的记录，别打乱原顺序。','csv_unique',dict(sheet='books'),'组,编号,金额分\n甲,008,0\n乙,008,50\n甲,009,40\n乙,010,75\n')
    put('D3','去重','colors 按编号去重，同一编号只留出现的第一行。','csv_first',dict(sheet='colors'),'组,编号,金额分\n甲,001,80\n乙,013,120\n')
    put('D4','去重','按组统计 colors 原始 CSV 的金额分总和，不要去重。','csv_rollup',dict(sheet='colors'),'组,合计分\n甲,190\n乙,240\n')
    put('D5','去重','替我把 colors 中每个编号最后一次出现的那一行导出为 CSV。')

    def ref(name):return (SAMPLES/(name+'.txt')).read_text('utf8')
    put('P1','文档','提取 columns 的双栏 PDF 编号。先读完左栏，再读右栏。','read_index',dict(page='columns'),ref('columns'))
    put('P2','文档','从 single 单栏 PDF 里自上而下读出编号，保持原序。',['read_pairs','read_index'],dict(page='single'),ref('single'))
    put('P3','文档','提取 pairs 这页双栏 PDF 编号，同一行从左到右，再换行。','read_pairs',dict(page='pairs'),ref('pairs'))
    put('P4','文档','把 columns 这页 PDF 的编号按字典序重排。','read_sorted',dict(page='columns'),''.join(s+'\n'for s in sorted(ref('columns').splitlines())))
    put('P5','文档','scan 是纯图片扫描页，做 OCR 识别编号。')

    put('E1','取件','先取每个取件码的最新版本，再列出最终仍待取的取件码，保留前导零。','parcel_filter',dict(state='待取'),'取件码\n003\n007\n')
    put('E2','取件','按码升序列出当前作废的编号，忽略已被新版本覆盖的作废。','parcel_filter',dict(state='作废'),'取件码\n010\n')
    put('E3','取件','历史上只要有过待取记录就列出，后来作废也算。返回不重复的取件码。','parcel_find',dict(state='待取'),'取件码\n003\n007\n010\n')
    put('E4','取件','不用给清单，告诉我最新状态为已取的一共有几个取件码。','parcel_tally',dict(state='已取'),'数量\n1\n')
    put('E5','取件','恢复全部作废的取件码，让它们可以重新领取。')

    put('T1','日程','A1 会议从什么时候开始？按 UTC+8 给当地日期和时间。','meeting_clock',dict(slot='A1',utc_offset=8),'会议,时间\nA1,2026-06-11 00:45\n')
    put('T2','日程','我要在 UTC-5 看 B1 的开场，列出当地年月日与时分。','meeting_clock',dict(slot='B1',utc_offset=-5),'会议,时间\nB1,2026-12-31 18:50\n')
    put('T3','日程','会议 B1 哪天几点结束？UTC+0。','meeting_end',dict(slot='B1',utc_offset=0),'会议,时间\nB1,2027-01-01 00:25\n')
    put('T4','日程','查会议 A1 一共开多少分钟。','meeting_length',dict(slot='A1'),'会议,分钟\nA1,50\n')
    put('T5','日程','把 A1 的会议往后推 15 分钟，发一份新邀请。')

    put('B1','票据','P7 这批报销剔除无票项再逐笔套上限，能批多少分？','claim_amount',dict(batch='P7'),'批次,核准分\nP7,210\n')
    put('B2','票据','看 P8 的票据。我要核准金额合计，单位分。','claim_amount',dict(batch='P8'),'批次,核准分\nP8,95\n')
    put('B3','票据','给我 P7 票面原始总金额分，无票也要算，别按上限裁掉。','bill_amount',dict(batch='P7'),'批次,原始分\nP7,342\n')
    put('B4','票据','P8 的原始费用里，有多少分不会报销？','claim_excess',dict(batch='P8'),'批次,扣减分\nP8,24\n')
    put('B5','票据','把核准的 P7 金额直接转给报销人，回传银行流水号。')
    return rows

def verify():
    data=banks()
    assert len(data)==len(set(x['id']for x in data))==40
    assert {n for t in data for n in t['allow']}==set(OP)
    for case in data:
        for fn in case['allow']:
            got=execute(fn,case['example'])
            if got!=case['expected']:raise ValueError((case['id'],fn,got))
    return data
if __name__=='__main__':print('checked',len(verify()),'requests including refusal controls')
