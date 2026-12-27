"""Does a query still work with different rows? No additional model calls."""
from copy import deepcopy
from pathlib import Path
import json
from with_table import m,grade,compute,evaluate
from test_main import reference,Q

# Two independent interventions, hold the request, column types and constraints fixed.
def edit(q,add):
    p=deepcopy(q)
    i=p['id'];r=p['rows']
    if add:
        more={
          'D01':[['009',101,'待取']], 'D02':[['周一','上午','南厅'],['周三','下午','北厅']],
          'D03':[['白','已交接',21,1]], 'D04':[['甲',150,200,17,'计费']],
          'D05':[['乙','B9','退款',37]], 'D06':[['T7','内',61,'普通']],
          'D07':[['乔',1,'报名']], 'D08':[['V5',9,11,5]],
          'D09':[['文件','f.bak.bak']], 'D10':[['甲',39,30,'有票']],
          'D11':[['R6','12:30','12:45']], 'D12':[['红',7,'合格']],
          'H01':[['001','借出']], 'H02':[['正文',7]],
          'H03':[['17','A','未回复']], 'H04':[['乙',3,'包','有效']],
          'H05':[['23:58','00:01']], 'H06':[['乙','退款',21,'批准']]}
        r.extend(more[i])
    else:
        # Preserve chronology of any task that depends on input order.
        if i=='D01' or i=='H01':
            for a in r:a[0]='1'+a[0][1:]
        elif i=='D02': r[0][1]='下午'
        elif i=='D03': r[0][2]+=4
        elif i=='D04': r[0][2]+=14
        elif i=='D05': r[1][3]+=13
        elif i=='D06': r[0][2]=58
        elif i=='D07': r[4][1]=2
        elif i=='D08': r[0][2]=17
        elif i=='D09': r[1][1]='f.BAK'
        elif i=='D10': r[0][1]=72
        elif i=='D11': r[0][2]='12:01'
        elif i=='D12': r[0][1]+=7
        elif i=='H02': r[0][1]=4
        elif i=='H03': r[1][2]=31
        elif i=='H04': r[0][1]=4
        elif i=='H05': r[0][0]='23:50'
        elif i=='H06': r[1][2]=90
    p['answer']=reference(p)
    if p['answer']==q['answer']:raise ValueError('No change in expected answer '+i)
    return p
def compare(report):
    pairs={i:[edit(q,False),edit(q,True)]for i,q in Q.items()}
    changes=[]
    for z in report['records']:
        if z['mode']!='query' or z['reason']!='pass':continue
        variants=[]
        for q in pairs[z['id']]:
            reason,out=grade(q,dict(response=z['raw'],status='ok',meta={'mode':'query'}))
            variants.append(dict(expected=q['answer'],got=out,rows=q['rows'],reason=reason))
        changes.append(dict(id=z['id'],seed=z['seed'],remained=all(i['reason']=='pass'for i in variants),variants=variants))
    return dict(source=report['source'],model=report['model'],tests=changes,queries=len(changes),both=sum(r['remained']for r in changes))
if __name__=='__main__':print(m.compact(compare(evaluate(m.BASE/'evidence/table.jsonl',Q))))
