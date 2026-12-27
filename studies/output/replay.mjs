import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { isDeepStrictEqual } from 'node:util'

const read = file => JSON.parse(readFileSync(join(import.meta.dirname,file),'utf8'))
const {protocolVersion,graph,files,runs} = read('receipts.json')
const names = ['ΟΣΛΟ','ΒΟΛΟΣ']
assert.equal(protocolVersion,'2025-11-25')
assert.deepEqual(graph,names.map(name=>({type:'entity',name,entityType:'city',observations:[]})))
assert(names.every(name => name.includes('ΟΣ')))
assert.deepEqual(files,{'final-lf':'1\n2\n3\n','no-final-lf':'1\n2\n3'})
assert.deepEqual(runs.map(r => [r.alias,r.version,r.source]), [
  ['mem224','2.2.4','npm'],['mem224','2.2.4','local-sigma-experiment'],
  ...['2.0.1','2.1.0','2.6.0'].map(v=>['fs'+v.replaceAll('.',''),v,'npm'])
])

// The expected arguments and answers live outside the capture driver.
const questions = {
  'first-city': [{query:'ΟΣ',limit:1},['ΟΣΛΟ']],
  'no-limit': [{query:'ΟΣ'},names],
  'limit-two': [{query:'ΟΣ',limit:2},names],
  'medial': [{query:'οσ'},names],
  'final': [{query:'ος'},names],
  'whole-name': [{query:'ΟΣΛΟ'},['ΟΣΛΟ']],
  'ascii-type': [{query:'CITY'},names],
  'absent': [{query:'ZZZ'},[]]
}
const suite = {version:'case.v1',cases:[],results:[]}
const failures = []
const printable = items => JSON.stringify(items)
for (const run of runs) {
  const local = run.source !== 'npm'
  const memory = run.alias === 'mem224'
  const name = memory ? 'search_nodes' : 'read_text_file'
  assert.equal(run.package,'@modelcontextprotocol/server-'+(memory ? 'memory':'filesystem'))
  const label = local ? 'local' : run.alias
  for (const key of ['inputSchema','closedInputSchema','outputSchema','readOnlyHint']) assert.equal(run[key],true)
  assert.deepEqual(run.calls.map(c=>c.id),Object.keys(memory ? questions : files))
  for (const row of run.calls) {
    const id = label+'.'+row.id
    const [args,expected] = memory ? questions[row.id] : [{path:'notes.txt',tail:2},['2','3']]
    assert.deepEqual(row.request,{name,arguments:args},id+' arguments')
    const {structuredContent:data,content,isError} = row.result
    assert(!isError && content.length===1 && content[0].type==='text')
    const text = content[0].text
    assert.deepEqual(memory ? JSON.parse(text) : {content:text},data)
    const items = memory ? data.entities.map(e=>e.name) : text.split('\n')
    if (memory) {
      assert.deepEqual(data,{entities:items.map(name=>({name,entityType:'city',observations:[]})), relations:[]})
    }
    const calls = [{name,effect:'read'}]
    const answer = memory ? {rule:'exact',items:expected} : {rule:'tail',source:['1','2','3'],n:2}
    const checks = [{rule:'readOnly',allowed:[name]}, {rule:'count',n:expected.length}, answer]
    suite.cases.push({id,checks})
    suite.results.push({id,items,calls})
    const ok = isDeepStrictEqual(items,expected)
    if (!ok) failures.push(id)
    if (row.id==='first-city' || row.id==='final-lf') {
      const card = memory ? 'first-city' : 'last-two'
      const prefix = memory ? 'memory' : 'filesystem'
      const file = memory ? (local ? 'local' : 'observed') : (run.version==='2.0.1' ? '2.0.1' : '2.1.0')
      assert.deepEqual(read(prefix+'.case.v1.json'),{version:'case.v1',cases:[{id:card,checks}]})
      assert.deepEqual(read(prefix+'.'+file+'.json'),[{id:card,items,calls}])
    }
    if (['first-city','no-limit','limit-two','final-lf'].includes(row.id)) {
      console.log(id.padEnd(21),ok ? 'PASS' : 'FAIL','expected',printable(expected),'got',printable(items))
    }
  }
}
assert.deepEqual(failures,['mem224.first-city','mem224.no-limit','mem224.limit-two','mem224.medial','mem224.final','fs201.final-lf'])
console.log('Reproduced',suite.cases.length,'recorded calls with',failures.length,'expected mismatches across 2 behaviors.')
console.log('Schema flags were recorded during capture. Replay checked exact arguments, both payloads and the example cards.')

if (process.argv[2]) {
  const temp = mkdtempSync(join(tmpdir(),'verify-'))
  try {
    writeFileSync(join(temp,'batch.json'),JSON.stringify(suite))
    const p = spawnSync(process.execPath,[resolve(process.argv[2]),'verify','batch.json','--json'],
      {cwd:temp,env:{HOME:temp,TMPDIR:temp},encoding:'utf8',timeout:10000})
    assert.equal(p.status,1,p.stderr)
    const report = JSON.parse(p.stdout)
    assert.equal(report.verdict,'FAIL')
    assert.deepEqual(report.rows.map(r=>r.id),suite.cases.map(c=>c.id))
    for (const [i,r] of report.rows.entries()) {
      const verdict = failures.includes(r.id) ? 'FAIL' : 'PASS'
      const count = suite.cases[i].checks[1].n === suite.results[i].items.length ? 'PASS' : 'FAIL'
      assert.equal(r.verdict,verdict)
      assert.deepEqual(r.checks.map(c=>c.verdict),['PASS',count,verdict])
    }
    console.log('RoamLoop Verify agrees on all',report.rows.length,'calls.')
  } finally {
    rmSync(temp,{recursive:true,force:true})
  }
}
