import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { once } from 'node:events'
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import Ajv2020 from 'ajv/dist/2020.js'

const root = import.meta.dirname
const deps = join(root, 'node_modules')
const utf8 = file => readFileSync(file, 'utf8')
const get = file => JSON.parse(utf8(file))
const lock = get(join(root, 'package-lock.json')).packages
const ajv = new Ajv2020({strict:true, allErrors:true})
const protocolVersion = '2025-11-25'
const clientInfo = {name:'fixture-check', version:'1.0.0'}
const graph = ['ΟΣΛΟ','ΒΟΛΟΣ'].map(name => ({type:'entity',name,entityType:'city',observations:[]}))
const jsonl = graph.map(row => JSON.stringify(row)).join('\n') + '\n'
const inputs = {
  'first-city': {query:'ΟΣ',limit:1},
  'no-limit': {query:'ΟΣ'},
  'limit-two': {query:'ΟΣ',limit:2},
  'medial': {query:'οσ'},
  'final': {query:'ος'},
  'whole-name': {query:'ΟΣΛΟ'},
  'ascii-type': {query:'CITY'},
  'absent': {query:'ZZZ'}
}
const files = {'final-lf':'1\n2\n3\n', 'no-final-lf':'1\n2\n3'}
const scratch = mkdtempSync(join(root, '.sample-'))
const permitted = ['--permission','--allow-fs-read='+deps,'--allow-fs-read='+scratch]
const env = {HOME:scratch, TMPDIR:scratch, MEMORY_FILE_PATH:join(scratch,'graph.jsonl')}

// Only a disposable copy is changed. No code is written inside node_modules.
function localExperiment() {
  const dir = join(scratch,'sigma')
  cpSync(join(deps,'mem224'),dir,{recursive:true})
  const entry = join(dir,'dist/index.js')
  const original = utf8(entry)
  const marker = 'async searchNodes(query, options = {}) {'
  const replacement = marker + `
        const fold = value => value.toLowerCase().replaceAll("ς", "σ");
        const needle = fold(query);`
  const changed = original.replace(marker, replacement)
    .replace(/(e\.name|e\.entityType|o)\.toLowerCase\(\)\.includes\(query\.toLowerCase\(\)\)/g, 'fold($1).includes(needle)')
  assert(changed.includes(replacement))
  assert.equal(changed.split('.includes(needle)').length, 4)
  writeFileSync(entry,changed)
  return entry
}

async function capture(alias, localEntry) {
  const memory = alias === 'mem224'
  const tool = memory ? 'search_nodes' : 'read_text_file'
  const metadata = get(join(deps,alias,'package.json'))
  const pinned = lock['node_modules/'+alias]
  assert.equal(metadata.version,pinned.version)
  assert.equal(metadata.name,pinned.name)
  const entry = localEntry ?? join(deps,alias,'dist/index.js')
  const child = spawn(process.execPath,[...permitted,entry,...(memory ? [] : [scratch])],
    {env,cwd:scratch,stdio:['pipe','pipe','pipe'],timeout:15000})
  child.stderr.resume()
  const closed = once(child,'close')
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]()
  let sequence = 0
  async function rpc(method, params, notification=false) {
    const msg = {jsonrpc:'2.0',method,params}
    if (!notification) msg.id = ++sequence
    child.stdin.write(JSON.stringify(msg)+'\n')
    if (notification) return
    for (;;) {
      const {done,value} = await lines.next()
      assert(!done,alias+' ended before '+method)
      const reply = JSON.parse(value)
      if (!('id' in reply)) continue
      assert.equal(reply.id, msg.id)
      assert(!reply.error,JSON.stringify(reply.error))
      return reply.result
    }
  }
  try {
    const hello = await rpc('initialize',{protocolVersion,capabilities:{},clientInfo})
    assert.equal(hello.protocolVersion,protocolVersion)
    assert.equal(hello.serverInfo.version,pinned.version)
    await rpc('notifications/initialized',{},true)
    const spec = (await rpc('tools/list',{})).tools.find(t => t.name === tool)
    assert.equal(spec.annotations.readOnlyHint,true)
    const original = ajv.compile(spec.inputSchema)
    const strict = ajv.compile({...spec.inputSchema,additionalProperties:false})
    const output = ajv.compile(spec.outputSchema)
    const calls = []
    for (const [id,x] of Object.entries(memory ? inputs : files)) {
      if (!memory) writeFileSync(join(scratch,'notes.txt'),x)
      const request = {name:tool,arguments:memory ? x : {path:'notes.txt',tail:2}}
      assert(original(request.arguments) && strict(request.arguments))
      assert(!strict({...request.arguments,unknown:0}))
      const result = await rpc('tools/call',request)
      assert(!result.isError && output(result.structuredContent))
      assert.equal(result.content.length,1)
      const block = result.content[0]
      assert.equal(block.type,'text')
      assert.deepEqual(memory ? JSON.parse(block.text) : {content:block.text},result.structuredContent)
      calls.push({id,request,result})
    }
    assert.equal(utf8(env.MEMORY_FILE_PATH),jsonl)
    return {alias,source:localEntry ? 'local-sigma-experiment' : 'npm',
      package:metadata.name,version:metadata.version,server:hello.serverInfo.name,
      inputSchema:true,closedInputSchema:true,outputSchema:true,readOnlyHint:true,calls}
  } finally {
    child.stdin.end()
    const [exit,signal] = await closed
    assert.equal(exit,0,alias+' exited '+exit+' '+signal)
  }
}

try {
  writeFileSync(env.MEMORY_FILE_PATH,jsonl)
  const experiment = localExperiment()
  for (const [entry,expected] of [[join(deps,'mem224/dist/index.js'),1],[experiment,0]]) {
    const check = spawnSync(process.execPath,[...permitted,'--allow-fs-write='+scratch,
      join(root,'../check-memory.mjs'),entry],{encoding:'utf8',env,cwd:scratch,timeout:10000})
    assert.equal(check.status,expected,check.stderr)
    if (expected) assert.match(check.stderr,/AssertionError/)
  }
  const runs = [await capture('mem224'),await capture('mem224',experiment)]
  for (const alias of ['fs201','fs210','fs260']) runs.push(await capture(alias))
  process.stdout.write(JSON.stringify({protocolVersion,clientInfo,graph,files,runs},null,2)+'\n')
} finally {
  rmSync(scratch,{recursive:true,force:true})
}
