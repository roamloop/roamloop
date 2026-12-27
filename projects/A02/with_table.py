"""A post-hoc comparison of three ways to deliver a table answer. Python 3.11+."""
from pathlib import Path
import argparse,sys,sqlite3,time,re,json,random
import main as m
sys.path.insert(0,str(m.BASE.parents[1]/'shared'))
from experiments import record,args
from model_port import key,pack,check

SQL_TEXT='你在完成表格交接。将要求翻译成一条简短的 SQLite SELECT 查询，可以用 WITH。表名 t，列名如表头，另有从 1 开始的整数列 _row 表示原顺序。编号和字符串保持文本，数值为整数。只允许读 t。输出最终查询，不加说明。结果是一列多行或一行多列，按行依次读取成一维数组。不要输出列名或额外字段。'
WORK_TEXT='你在完成表格交接。严格按当次要求处理。可以逐行列出简短的工作表或算式进行核对。最后一行只交付一个 JSON 对象，唯一的键为 "answer"，值为一维数组。'
BASE_TEXT=m.SYSTEM
ALLOWED='count sum max min abs avg substr substring length upper lower round instr cast row_number rank dense_rank lead lag first_value last_value trim rtrim ltrim strftime julianday time date datetime unixepoch printf replace ifnull nullif coalesce iif like glob sign floor ceil ceiling mod total group_concat'.split()

def authorized(action,p1,p2,db,trigger):
    if action==sqlite3.SQLITE_READ and p1=='t' and db in ('main',None):return sqlite3.SQLITE_OK
    if action==sqlite3.SQLITE_SELECT:return sqlite3.SQLITE_OK
    if action==sqlite3.SQLITE_FUNCTION and str(p2).lower()in ALLOWED:return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY

def compute(q,text):
    # No external database or user connection. Only one SELECT over the supplied table.
    sql=text.strip()
    match=re.fullmatch(r'```(?:sqlite|sql)?\s*\n([\s\S]+?)\n```',sql,flags=re.I)
    if match:sql=match.group(1)
    check(0<len(sql)<=3072 and re.match(r'(?i)^(select|with)\b',sql),'Query must start with SELECT or WITH.')
    cols=q['columns'];rows=q['rows']
    check(len(cols)<=24 and len(rows)<=500 and all(1<=len(x)<=70 and x!='_row'and not any(c in x for c in ['"','\x00']) for x in cols),'Invalid headings.')
    check(len(pack(q))<=40000,'Table too large.')
    db=sqlite3.connect(':memory:',isolation_level=None)
    try:
        db.execute('pragma temp_store=memory')
        db.execute("pragma trusted_schema=OFF")
        db.execute('CREATE TABLE t (_row INTEGER PRIMARY KEY,'+','.join('"'+s+'"' for s in cols)+')')
        db.executemany('INSERT INTO t VALUES('+','.join(['?']*(len(cols)+1))+')',[(i+1,*r)for i,r in enumerate(rows)])
        db.execute("pragma query_only=ON")
        for limit,v in [('SQL_LENGTH',6144),('LENGTH',65536),('VDBE_OP',8000),('COMPOUND_SELECT',8),('FUNCTION_ARG',16),('ATTACHED',0),('VARIABLE_NUMBER',0),('EXPR_DEPTH',40),('COLUMN',48),('LIKE_PATTERN_LENGTH',160)]:
            db.setlimit(getattr(sqlite3,'SQLITE_LIMIT_'+limit),v)
        db.set_authorizer(authorized)
        start=time.monotonic();steps=[0]
        def progress():
            steps[0]+=100
            return 1 if time.monotonic()-start>.2 or steps[0]>80000 else 0
        db.set_progress_handler(progress,100)
        result=db.execute(sql)
        data=[]
        for i,row in enumerate(result):
            check(i<600 and (len(row)==1 or not i),'Expected one row or one column.')
            check(all(type(v)in(str,int,float,type(None))for v in row),'Unexpected value type.')
            data.extend(row)
        check(len(pack(data))<=32000,'Result too large.')
        return data
    finally:db.close()

def jobs(qs):
    out=[]
    for i,q in qs.items():
        for mode,sysmsg in [('direct',BASE_TEXT),('worksheet',WORK_TEXT),('query',SQL_TEXT)]:
            for seed in m.DEFAULT_SEEDS:
                msgs=m.prompt(q,'');msgs[0]['content']=sysmsg
                out.append(dict(label='table-v1-'+i+'-'+mode+'-'+str(seed),meta={'id':i,'mode':mode,'seed':seed,'case_hash':m.digest(q)},
                                limit=384,seed=seed,messages=msgs))
    random.Random(3914).shuffle(out)
    return out

def grade(q,z):
    response=z['response']
    if z['status']!='ok':return z['status'],None
    kind=z['meta']['mode']
    if kind=='query':
        try:data=compute(q,response);response=pack({'answer':data})
        except (ValueError,TypeError,sqlite3.Error,MemoryError,OverflowError):return 'query_error',None
    elif kind=='worksheet':
        response=response.strip().split('\n')[-1].strip()
    return m.grade(response,q['answer']),response

def evaluate(path,qs):
    expected={i['label']:i for i in jobs(qs)}
    records=list(m.iter_records(path))
    m.fail(len(records)==len(expected)and len({x['manifest']for x in records})==1,'Need one complete journal.')
    out=[];stats={}
    for x in records:
        job=expected.pop(x['label'])
        check(x['job_hash']==key(job) and x['meta']==job['meta'],'Journal mismatch.')
        i=x['meta']['id'];mode=x['meta']['mode'];q=qs[i]
        code,returned=grade(q,x)
        stats.setdefault(q.get('split','main')+'-'+mode,[]).append(code=='pass')
        out.append(dict(id=i,mode=mode,reason=code,output=returned,raw=x['response'],elapsed_ms=x['elapsed_ms'],seed=x['meta']['seed'],input_tokens=x.get('input_tokens'),output_tokens=x.get('output_tokens')))
    return dict(source=records[0]['source'],model=records[0]['model_requested'],model_returned=sorted({r.get('model_returned')or ''for r in records}),
                counts={k:dict(trials=len(v),passed=sum(v))for k,v in stats.items()},sqlite=sqlite3.sqlite_version,records=out)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);args(p);p.add_argument('--score',type=Path)
    m.verify();cfg=p.parse_args();qs=m.tasks(m.BASE/'tasks.json')
    if cfg.score:print(pack(evaluate(cfg.score,qs)))
    else:record(jobs(qs),cfg)
