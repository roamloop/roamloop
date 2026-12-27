import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {sandbox,sample} from '../harness.mjs'

test('same name across skill and slash command, folded description, no execution',t=>{
  const {file,write,json}=sandbox(t)
  write('.claude/skills/ship/SKILL.md','---\nname: ship\ndescription: >-\n  发布时\n  检查目标\nallowed-tools:\n  - Read\n  - Write\n  - WebFetch\n  - Bash\ndisable-model-invocation: true\n---\nrun something')
  write('.codex/commands/Ship.md','---\ndescription: deploy\n---')
  write('.openclaw/skills/show/SKILL.md','---\nname: show\ndescription: "show data"\n---')
  write('node_modules/nope/SKILL.md','invalid')
  fs.symlinkSync(file('.'),file('loop'))
  const r=json(['xray','.','.claude'])
  assert.equal(r.skills.length,3)
  assert.equal(r.conflicts.length,1)
  assert.equal(r.conflicts[0].files.length,2)
  const ship=r.skills.find(s=>s.name==='ship')
  assert.equal(ship.trigger,'发布时 检查目标')
  assert.equal(ship.hints.length,4)
  assert.equal(ship.granted,'unknown')
  assert.equal(ship.manual,true)
  assert.equal(ship.line,2)
})
test('canonical UTF-8 schema duplicates, destructive siblings and config privacy', t=>{
  const {write,run,json,file}=sandbox(t)
  write('.codex/config.toml','[mcp_servers.docs]\nurl = "HIDDEN"')
  write('.cursor/mcp.json',{mcpServers:{api:{command:'touch',args:['bad'],env:{TOKEN:'HIDDEN'}}}})
  const s={type:'object',title:'中文'}
  write('tools.json',{result:{tools:[{name:'get_sheet',inputSchema:s},{name:'delete_sheet',inputSchema:{title:'中文',type:'object'}}]}})
  const r=json(['xray'])
  assert.equal(r.servers.length,2)
  assert.ok(!JSON.stringify(r).includes('HIDDEN'))
  assert.ok(!fs.existsSync(file('bad')))
  assert.equal(r.redundantBytes,Buffer.byteLength(JSON.stringify(s)))
  assert.equal(r.schemaBytes,r.redundantBytes*2)
  assert.deepEqual(r.risks[0].related,['get_sheet','delete_sheet'])
  assert.match(run(['xray',sample('mcp')]),/delete_sheet/)
})
test('empty roots, explicit missing root and unreadable snapshots', t=>{
  const {write,json}=sandbox(t)
  assert.equal(json(['xray']).scanned,0)
  json(['xray','missing'],2)
  write('.mcp.json','{"secret":"bad"')
  write('tools.json','x'.repeat(1048577))
  const report=json(['xray'],3)
  assert.equal(report.warnings.length,2)
  assert.ok(!JSON.stringify(report).includes('secret'))
})
