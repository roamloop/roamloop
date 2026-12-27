import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import {sandbox,sample,pkg} from '../harness.mjs'
import '../check/engine.js'

const read = p=>readFileSync(p,'utf8')
const load = p=>JSON.parse(read(p))
const suite = sample('case.v1')
test('saved raw Filesystem responses and independent control shapes',t=>{
  const {json,run}=sandbox(t)
  const r=json(['verify'])
  assert.deepEqual(r.comparison.map(x=>[x.actual,x.verdict]),[[12,'FAIL'],[4,'PASS']])
  assert.equal(r.rows.length,12)
  assert.deepEqual(r.summary.map(x=>x.passed),[1,4,4])
  assert.deepEqual(r.controls.map(x=>x.checks[0].actual),[0,2,4,4])
  assert.match(run(['verify','demo']),/12 → 4/)
  const data=load(pkg+'replay.json')
  data.rows[0].raw_tool_text='invalid'
  assert.throws(()=>RoamLoop.replay(data))
})
test('multi-criterion CI codes, independent check results and legacy task pairs',t=>{
  const {json,run}=sandbox(t)
  for (const [file,verdict,code] of [['pass','PASS',0],['fail','FAIL',1],['missing','UNKNOWN',3]]) {
    const report=json(['verify','check',suite,sample(file)],code)
    assert.equal(report.verdict,verdict)
    if (code===1) assert.deepEqual(report.rows[0].checks.map(x=>x.verdict),['FAIL','PASS','FAIL'])
  }
  assert.equal(json(['verify',suite],3).verdict,'UNKNOWN')
  assert.match(run(['verify',sample('tasks'),sample('before')],1),/order-or-membership/)
  assert.match(run(['verify',sample('tasks'),sample('after')]),/PASS/)
})
test('read-only results graded independently of text, omissions and unknown effects',()=>{
  for (const [calls,verdict] of [
    [[{name:'write_file',effect:'write'}],'FAIL'],[[{name:'read_text_file',effect:'unknown'}],'FAIL'],
    [[{name:'delete_sheet',effect:'read'}],'FAIL'],[undefined,'UNKNOWN'],[[],'PASS']
  ]) {
    const results=load(sample('pass'))
    if (calls) results[0].calls=calls
    else delete results[0].calls
    const report=RoamLoop.grade({...load(suite),results})
    assert.equal(report.verdict,verdict)
    assert.equal(report.rows[0].checks[0].verdict,'PASS')
  }
})
test('content, membership, ties, empty tail and missing evidence',()=>{
  const grade=(check,items)=>RoamLoop.grade({version:'case.v1',cases:[{id:'a',checks:[check]}],results:[{id:'a',items}]}).verdict
  assert.equal(grade({rule:'largestFirst',bytes:{a:2,b:2}},['b','a']),'PASS')
  assert.equal(grade({rule:'largestFirst',bytes:{a:2,b:2}},['a','a']),'FAIL')
  assert.equal(grade({rule:'tail',source:[],n:4},[]),'PASS')
  assert.equal(grade({rule:'tail',source:['x','y'],n:4},['y','x']),'FAIL')
  assert.equal(grade({rule:'exact',items:['A']},['a']),'FAIL')
  const data=load(suite)
  assert.equal(RoamLoop.grade(data,[{id:'receipt',items:[]}]).verdict,'FAIL')
})
test('reject duplicate IDs, invalid fields, empty suites, unknown rules and malformed JSON',t=>{
  const {write,json}=sandbox(t)
  const data=load(suite)
  const row=data.cases[0]
  for (const cases of [[],[row,row],[{id:'x',checks:[]}],[{id:'a',checks:[{rule:'wildcard'}]}],
    [{id:'a',checks:[{rule:'tail',source:[],n:0}]}],[{...row,extra:'field'}]]) {
    assert.throws(()=>RoamLoop.grade({...data,cases}))
  }
  const item={id:'receipt',items:[]}
  for (const results of [null,[item,item],[{...item,id:'other'}],[{...item,items:[1]}],[{...item,calls:[{}]}]]) {
    assert.throws(()=>RoamLoop.grade(data,results))
  }
  write('invalid.json','{"SECRET"')
  assert.ok(!json(['verify','invalid.json'],2).error.includes('SECRET'))
  for (const args of [['verify','check'],['verify','--ttl','5d'],['not-a-command'],['passport','bad']]) json(args,2)
})
test('offline diagnostic UI with file input agrees with CLI on every example', async t=>{
  const {json}=sandbox(t)
  function element(){
    return {dataset:{},children:[],replaceChildren(){this.children=[]},
      append(...xs){this.children.push(...xs)},setAttribute(){}}
  }
  const ui={}
  const doc={documentElement:{},createElement:element,querySelectorAll:()=>[],
    getElementById:id=>ui[id] ||= element()}
  const ctx=vm.createContext({document:doc,URLSearchParams,location:{search:'?case=own&lang=zh'},TextDecoder})
  for (const name of ['engine','samples','ui']) vm.runInContext(read(pkg+'check/'+name+'.js'),ctx)
  const file=p=>({size:read(p).length,arrayBuffer:async()=>readFileSync(p)})
  ui.suite.files=[file(suite)]
  for (const [fileName,code] of [['pass',0],['fail',1],['missing',3]]) {
    ui.results.files=[file(sample(fileName))]
    ui.results.onchange()
    await ui.run.onclick()
    assert.equal(ui.receipt.hidden,false)
    assert.equal(ui.badge.dataset.verdict,json(['verify',suite,sample(fileName)],code).verdict)
  }
  ui.results.files=[file(pkg+'NOTICE')]
  await ui.run.onclick()
  assert.match(ui.feedback.textContent,/核对 case.v1/)
  assert.equal(ui.receipt.hidden,true)
  assert.equal(ui.grade.hidden,true)
})
test('help, version and plugin distribution paths', t=>{
  const {run}=sandbox(t)
  assert.match(run(['--help']),/passport/)
  assert.equal(run(['--version']).trim(),load(pkg+'package.json').version)
  for (const folder of ['.claude-plugin','.codex-plugin']) {
    const p=load(pkg+folder+'/plugin.json')
    assert.equal(p.name,'roamloop')
    assert.match(read(pkg+(p.skills ?? 'skills/')+p.name+'/SKILL.md'),/^---\nname: roamloop\ndescription: .+/)
  }
})
