import test from 'node:test'
import A from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import {spawnSync} from 'node:child_process'

const base=path.resolve(import.meta.dirname,'../skills/roamloop')
const contract={version:'case.v1',cases:[{id:'box1',checks:[
  {rule:'readOnly',allowed:['status']},{rule:'count',n:1},{rule:'exact',items:['matched']}]},
  {id:'box2',checks:[{rule:'exact',items:['cancelled']}]}]}
const ok=[{id:'box1',items:['matched'],calls:[{name:'status',effect:'read'}]},{id:'box2',items:['cancelled']}]
const bad=[ok[0],{id:'box2',items:['private-placeholder']}]
function setup(t) {
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'pick '))
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}))
  const kit=path.join(root,'unpacked')
  fs.cpSync(base,kit,{recursive:true})
  let i=0
  return function run(exit,...args){
    const files=args.map(a=>{
      if(typeof a==='string' && a.startsWith('--'))return a
      const p=path.join(root,'local-name-'+(++i)+'.json')
      fs.writeFileSync(p,typeof a==='string'?a:JSON.stringify(a))
      return p
    })
    const r=spawnSync(process.execPath,[path.join(kit,'scripts/pick.mjs'),...files],{cwd:root,env:{},encoding:'utf8',timeout:15000})
    A.equal(r.status,exit,r.stderr)
    A.doesNotMatch(r.stderr+r.stdout,/local-name|private-placeholder/)
    return JSON.parse(exit===2?r.stderr:r.stdout)
  }
}
test('two published versions in recorded order and a no-match control',t=>{
  const run=setup(t), d=run(0,'--demo')
  for (const k of ['case.v1','2.0.1','2.1.0']) {
    const f='filesystem.'+k+'.json'
    A.deepEqual(fs.readFileSync(path.join(base,'assets/fs',f)),fs.readFileSync(path.resolve(base,'../../examples',f)))
  }
  A.equal(d.labels[d.selected-1],'Filesystem 2.1.0')
  A.deepEqual(d.candidates[0].checks.map(x=>x.rule),['tail'])
  const n=run(1,'--orders')
  A.equal(n.selected,null)
  A.equal(n.action,'no_match')
  A.deepEqual(n.candidates.map(x=>x.case),['warehouse_first','one_completed'])
})
test('strict priority, no forced tie-breaking, no output leakage',t=>{
  const run=setup(t)
  const x=run(0,contract,bad,ok,ok)
  A.equal(x.selected,2)
  A.deepEqual(x.passing,[2,3])
  A.equal(run(0,contract,[...ok].reverse(),[]).selected,1)
  A.equal(run(1,contract,bad,bad).selected,null)
})
test('ask for one missing sample, not for everything',t=>{
  const run=setup(t)
  let x=run(3,contract,[],ok)
  A.deepEqual(x.next,{position:1,case:'box1',missing:['calls','items']})
  A.equal(x.action,'need_sample')
  A.equal(x.selected,null)
  A.deepEqual(x.passing,[2])
  x=run(3,contract,[{id:'box1',items:['matched']},ok[1]],ok)
  A.deepEqual(x.next,{position:1,case:'box1',missing:['calls']})
  x=run(3,contract,[ok[0]],ok)
  A.deepEqual(x.next,{position:1,case:'box2',missing:['items']})
  A.equal(run(0,contract,bad,ok).selected,2)
})
test('failures dominate unknown evidence in the same candidate',t=>{
  const run=setup(t)
  A.equal(run(0,contract,[bad[1]],ok).selected,2)
  A.equal(run(1,contract,[{...ok[0],calls:[{name:'status',effect:'write'}]}]).action,'no_match')
})
test('reject incomplete contracts, count-only, duplicates and malformed backups',t=>{
  const run=setup(t)
  run(2,{version:'case.v1',cases:[{id:'box1',checks:[{rule:'count',n:1}]}]},[ok[0]])
  run(2,contract,ok,'{')
  run(2,contract,[...ok,ok[0]])
  run(2,contract,'[{"id":"box1","i\\u0064":"box2","items":[]}]')
  run(2,contract,...Array(17).fill(ok))
  run(2,{...contract,results:[]},ok)
  run(2,contract,[{id:'box1',items:[123]}])
})
