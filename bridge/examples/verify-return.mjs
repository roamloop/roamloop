// Source checkout only. The only tool called is lookup_tool on a synthetic catalog.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'

const here = path => fileURLToPath(new URL(path, import.meta.url))
const bridge = here('../bin/roamloop.cjs')
const catalog = here('./tools/audit.json')
const suite = {version:'case.v1', cases:[{id:'reader', checks:[
  {rule:'count', n:1}, {rule:'exact', items:['read_sheet']}
]}]}

async function check() {
  await import('../../check/engine.js')
  const server = spawn(process.execPath, [bridge,'mcp','--group','route','--catalog',catalog],
    {env:{}, stdio:['pipe','pipe','ignore']})
  const closed = once(server,'close')
  const lines = createInterface({input:server.stdout, crlfDelay:Infinity})
  const replies = lines[Symbol.asyncIterator]()
  const deadline = setTimeout(() => server.kill(), 10000)
  let id = 0
  const send = msg => server.stdin.write(JSON.stringify({jsonrpc:'2.0',...msg})+'\n')
  async function request(method,params) {
    send({id:++id,method,params})
    const next = await replies.next()
    assert.equal(next.done,false)
    const msg = JSON.parse(next.value)
    assert.equal(msg.jsonrpc,'2.0')
    assert.equal(msg.id,id)
    assert.ok(msg.result && !msg.error && !msg.result.isError)
    return msg.result
  }
  try {
    const protocolVersion = '2025-11-25'
    const hello = await request('initialize',{protocolVersion,capabilities:{},
      clientInfo:{name:'local-acceptance',version:'1'}})
    assert.equal(hello.protocolVersion,protocolVersion)
    send({method:'notifications/initialized'})
    const {tools} = await request('tools/list',{})
    assert.deepEqual(tools.map(t=>t.name).sort(),['lookup_tool','tool_trial'])
    const checks = []
    for (const task of ['read sheet','read sheet structure']) {
      const reply = await request('tools/call',{name:'lookup_tool',arguments:{task,limit:1}})
      const returned = reply.structuredContent
      assert.deepEqual(returned,JSON.parse(reply.content[0].text))
      const items = returned.results.map(item=>item.name)
      const report = RoamLoop.grade(suite,[{id:'reader',items}])
      const [count, exact] = report.rows[0].checks
      checks.push({task,items,count:count.verdict,exact:exact.verdict})
    }
    server.stdin.end()
    assert.deepEqual(await closed,[0,null])
    const reproduced = checks[0].items[0]==='delete_sheet' && checks[0].exact==='FAIL'
      && checks[1].exact==='PASS' && checks.every(c=>c.count==='PASS')
    console.log(JSON.stringify({reproduced,tool:'lookup_tool',expected:'read_sheet',checks}))
    if (!reproduced) process.exitCode = 1
  } finally {
    clearTimeout(deadline)
    lines.close()
    if (server.exitCode === null) server.kill()
  }
}
check().catch(() => {
  console.error('Check failed. Use Node 22+ in the full RoamLoop source checkout with bridge and check directories.')
  process.exitCode = 2
})
