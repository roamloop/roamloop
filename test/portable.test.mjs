import test from 'node:test'
import A from 'node:assert/strict'
import {fileURLToPath} from 'node:url'
import fs from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import {spawnSync} from 'node:child_process'

const base = fileURLToPath(new URL('../skills/roamloop',import.meta.url))
const engine = fileURLToPath(new URL('../check/engine.js',import.meta.url))
const suite={version:'case.v1',cases:[{id:'a',checks:[{rule:'count',n:1},{rule:'exact',items:['a']},
    {rule:'readOnly',allowed:['lookup']}]}]}
const ok={id:'a',items:['a'],calls:[{name:'lookup',effect:'read'}]}
function fixture(t){
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'results '))
  t.after(()=>fs.rmSync(tmp,{recursive:true,force:true}))
  const install=path.join(tmp,'custom location','roamloop')
  fs.cpSync(base,install,{recursive:true})
  const write=(name,obj)=>{
    const f=path.join(tmp,name)
    fs.writeFileSync(f, typeof obj==='string'?obj:JSON.stringify(obj))
    return f
  }
  const run=(code,...args)=>{
    const r=spawnSync(process.execPath,[path.join(install,'scripts','compare.mjs'),...args],
      {cwd:tmp,encoding:'utf8',timeout:10000,env:{}})
    A.equal(r.status,code,r.stderr||r.stdout)
    return code===2 ? r.stderr : JSON.parse(r.stdout)
  }
  return {write,run,install}
}
test('isolated folder reproduces both directions of the seven-of-eight example',t=>{
  const {run,install}=fixture(t)
  A.deepEqual(fs.readFileSync(path.join(install,'scripts','engine.js')),fs.readFileSync(engine))
  const doc=run(1,'--demo')
  A.equal(doc.example,true)
  A.deepEqual(doc.before.counts,{PASS:7, FAIL:1, UNKNOWN:0})
  A.deepEqual(doc.before.counts,doc.after.counts)
  A.deepEqual(doc.regressed,['one_completed'])
  A.deepEqual(doc.repaired,['warehouse_first'])
})
test('a new mismatch and a lost observation cannot cancel an improvement',t=>{
  const {run,write}=fixture(t)
  const file=write('s',suite)
  const before=write('b',[{...ok,items:[]}])
  const after=write('a',[{...ok,items:['do-not-print'],calls:[{name:'lookup',effect:'write'}]}])
  const result=run(1,file,before,after)
  A.deepEqual(result.regressed,['a'])
  A.deepEqual(result.repaired,['a'])
  A.deepEqual(result.attention[0].checks.map(x=>x.check),[1,2,3])
  A.ok(!JSON.stringify(result).includes('do-not-print'))
  const missing=run(3,file,after,write('missing',[]))
  A.deepEqual(missing.lost_evidence,['a'])
  A.deepEqual(missing.regressed,[])
  A.equal(run(0,file,write('positive',[ok])).after.verdict,'PASS')
  A.deepEqual(run(1,file,write('partial',[]),before).gained_evidence,['a'])
})
test('reject repeated JSON fields, invalid IDs, large or malformed input without file paths',t=>{
  const {run,write}=fixture(t)
  const file=write('s',suite)
  for(const candidate of [[ok,ok],[{...ok,id:'b'}],'{', '{}', ' '.repeat(1048577),
    '[{"id":"a","i\\u0064":"a","items":[]}]']){
    const out=run(2,file,write('private-name',candidate))
    A.ok(!out.includes('private-name'))
  }
  const quotedID='he said "hello": {}'
  A.equal(run(0,write('q',{version:'case.v1',cases:[{id:'a',checks:[{rule:'exact',items:[quotedID]}]}]}),
     write('reply',[{id:'a',items:[quotedID]}])).after.verdict,'PASS')
})
test('real Memory sample has one named regression and one repair in reverse',t=>{
  const {run}=fixture(t)
  const ex=fileURLToPath(new URL('../examples/',import.meta.url))
  const c=ex+'memory.case.v1.json',a=ex+'memory.observed.json',b=ex+'memory.local.json'
  A.deepEqual(run(0,c,a,b).repaired,['first-city'])
  A.deepEqual(run(1,c,b,a).regressed,['first-city'])
})
