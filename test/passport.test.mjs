import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {sandbox} from '../harness.mjs'

const store = '.roamloop/passport.json'
const hosts = ['CLAUDE.md','AGENTS.md','.cursor/rules/roamloop.mdc','MEMORY.md']

test('clean preview, add, actual four destinations, idempotent sync, undo and resync', t=>{
  const {passport,cwd,read,file}=sandbox(t)
  assert.equal(passport().targets.length,4)
  passport(['add','voice','简洁','--dry-run'])
  passport(['sync','--dry-run'])
  assert.deepEqual(fs.readdirSync(cwd),[])
  passport(['add','voice','简洁'])
  const preview = passport(['preview'])
  assert.ok(preview.targets.every(r=>r.change==='create' && r.preferences[0].text==='简洁'))
  assert.deepEqual(fs.readdirSync(cwd),['.roamloop'])
  passport(['sync'])
  for (const p of hosts) assert.match(read(p),/简洁/)
  assert.match(read(hosts[2]),/^---\ndescription: .*\nalwaysApply: true\n---/)
  assert.ok(!fs.existsSync(file('GEMINI.md')))
  const stamp = fs.statSync(file(hosts[0])).mtimeMs
  assert.ok(passport(['sync']).targets.every(r=>r.change==='unchanged'))
  assert.equal(fs.statSync(file(hosts[0])).mtimeMs,stamp)
  passport(['undo'])
  for (const p of hosts) assert.ok(!fs.existsSync(file(p)))
  passport(['sync'])
  assert.match(read(hosts[0]),/简洁/)
})

test('preserves BOM, CRLF, empty existing file, no final newline, edits and mode', t=>{
  const {passport,write,read,file}=sandbox(t)
  const base = '\uFEFF# Mine\r\nHi'
  write('CLAUDE.md',base)
  fs.chmodSync(file('CLAUDE.md'),0o640)
  write('MEMORY.md','')
  passport(['add','a','one'])
  passport(['sync'])
  assert.ok(!/(?<!\r)\n/.test(read('CLAUDE.md')))
  assert.equal(fs.statSync(file('CLAUDE.md')).mode & 0o777,0o640)
  fs.appendFileSync(file('AGENTS.md'),'outside\n')
  passport(['revoke','a'])
  assert.equal(read('CLAUDE.md'),base)
  assert.equal(read('MEMORY.md'),'')
  assert.equal(read('AGENTS.md'),'outside\n')
})
test('expiry evaluated at sync, optional Gemini and scope',t=>{
  const {passport,read,write,file}=sandbox(t)
  passport(['add','a','temporary','--ttl','1d','--hosts','codex,gemini'])
  const state = JSON.parse(read(store))
  const rule = state.rules[0]
  assert.equal(Date.parse(rule.expiresAt)-Date.parse(rule.createdAt),86400000)
  passport(['sync'])
  assert.ok(!fs.existsSync(file('CLAUDE.md')))
  assert.match(read('GEMINI.md'),/temporary/)
  rule.createdAt='2001-01-01T00:00:00.000Z'
  rule.expiresAt='2001-01-02T00:00:00.000Z'
  write(store,state)
  assert.deepEqual(passport(['sync']).inactive,['a'])
  assert.ok(!fs.existsSync(file('GEMINI.md')))
  assert.ok(!fs.existsSync(file('AGENTS.md')))
})
test('withdrawal dominates old import and restoring only old source file', t=>{
  const {passport,write,read,file}=sandbox(t)
  passport(['add','private','old rule'])
  passport(['sync'])
  const old=read(store)
  write('old.json',old)
  passport(['revoke','private','--dry-run'])
  assert.equal(read(store),old)
  passport(['revoke','private'])
  assert.ok(!read(store).includes('old rule'))
  assert.deepEqual(passport(['import','old.json']).active,[])
  write(store,old)
  assert.deepEqual(passport(['sync']).revoked,['private'])
  assert.ok(!fs.existsSync(file('CLAUDE.md')))
  passport(['add','private','resurrect'],2)
})
test('imports merge by immutable ID, reject contradictory content and missing consent',t=>{
  const {passport,write,read}=sandbox(t)
  passport(['add','a','first'])
  const data=JSON.parse(read(store))
  data.rules[0].text='second'
  write('copy.json',data)
  passport(['import','copy.json'],2)
  data.rules[0].id='b'
  write('copy.json',data)
  assert.deepEqual(passport(['import','copy.json']).active,['a','b'])
  data.rules[0].consent=false
  write('copy.json',data)
  passport(['import','copy.json'],2)
})
test('changed block stops all host updates, failed withdrawal stays recorded',t=>{
  const {passport,write,read}=sandbox(t)
  passport(['add','a','old'])
  passport(['sync'])
  const old=read('MEMORY.md')
  write('MEMORY.md',old.replace('old','manual'))
  assert.match(passport(['revoke','a'],2).error,/incomplete/)
  assert.match(read('CLAUDE.md'),/old/)
  assert.deepEqual(JSON.parse(read('.roamloop/revoked.json')),['a'])
  write('MEMORY.md',old)
  assert.deepEqual(passport(['sync']).active,[])
})
test('does not overwrite unmanaged Cursor rule, symlink file or parent',t=>{
  const {passport,write,read,file}=sandbox(t)
  passport(['add','a','x'])
  write(hosts[2],'keep')
  passport(['sync'],2)
  assert.equal(read(hosts[2]),'keep')
  assert.ok(!fs.existsSync(file('CLAUDE.md')))
  fs.rmSync(file('.cursor'),{recursive:true})
  fs.symlinkSync(file('.roamloop'),file('.cursor'))
  passport(['sync'],2)
  fs.unlinkSync(file('.cursor'))
  fs.symlinkSync(file(store),file('MEMORY.md'))
  passport(['sync'],2)
  assert.ok(!fs.existsSync(file('CLAUDE.md')))
})
test('invalid input and active lock cannot write rules',t=>{
  const {passport,file}=sandbox(t)
  for (const args of [['a','line\nbreak'],['a','<!-- roamloop:end -->'],['../id','x'],['a','x','--ttl','0d'],
    ['a','x','--hosts','toString'],['a','','--ttl','1h']]) passport(['add',...args],2)
  fs.mkdirSync(file('.roamloop/passport.lock'),{recursive:true})
  passport(['sync'],2)
  assert.ok(!fs.existsSync(file(store)))
})
test('revoke does not publish staged preferences and imported tombstones take effect immediately',t=>{
  const {passport,read,write,file}=sandbox(t)
  passport(['add','keep','first'])
  passport(['add','remove','second'])
  passport(['sync'])
  passport(['add','pending','do not publish'])
  passport(['revoke','remove'])
  assert.match(read('AGENTS.md'),/first/)
  assert.doesNotMatch(read('AGENTS.md'),/second|do not publish/)
  write('incoming.json',{version:1,rules:[],revoked:['keep']})
  passport(['import','incoming.json'])
  assert.ok(!fs.existsSync(file('AGENTS.md')))
  assert.deepEqual(passport().active,['pending'])
})
test('undo works without a readable source and keeps it unchanged',t=>{
  const {passport,read,write,file}=sandbox(t)
  passport(['add','x','local'])
  passport(['sync'])
  write(store,'corrupt')
  passport(['undo'])
  assert.ok(!fs.existsSync(file('CLAUDE.md')))
  assert.equal(read(store),'corrupt')
})
test('failure during second rename rolls back first host, leaves no scratch file', async t=>{
  const {cwd,write,read}=sandbox(t)
  const {commit}=await import('../lib/io.mjs')
  const previous=process.cwd()
  write('first','original')
  write('second','unchanged')
  const rename=fs.renameSync
  const mock=t.mock.method(fs,'renameSync',(source,destination)=>{
    if (destination==='second') throw new Error('simulated I/O failure')
    return rename(source,destination)
  })
  try {
    process.chdir(cwd)
    assert.throws(()=>commit([
      {file:'first',before:'original',after:'new'},
      {file:'second',before:'unchanged',after:'new'}
    ]),/simulated I\/O failure/)
    assert.equal(read('first'),'original')
    assert.equal(read('second'),'unchanged')
    assert.deepEqual(fs.readdirSync(cwd).sort(),['first','second'])
  } finally {
    mock.mock.restore()
    process.chdir(previous)
  }
})
test('human-readable undo and dry run preserve source',t=>{
  const {run,read}=sandbox(t)
  run(['passport','add','x','sample'])
  run(['passport','sync'])
  const state=read(store)
  for (const flags of [['--dry-run'],[]]) assert.match(run(['passport','undo',...flags]),/undo/)
  assert.equal(state,read(store))
})
