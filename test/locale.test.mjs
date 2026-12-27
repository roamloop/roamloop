import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {mkdirSync, readdirSync} from 'node:fs'
import {join} from 'node:path'
import {sandbox, sample, pkg} from '../harness.mjs'

// Start each CLI outside its package with an empty HOME and no inherited locale.
function fixture(t) {
  const files = sandbox(t)
  const home = files.file('.empty-home')
  mkdirSync(home)
  const run = (args,code=0,locale={})=>{
    const p = spawnSync(process.execPath,[join(pkg,'cli.mjs'),...args],{
      cwd:files.cwd,env:{HOME:home,...locale},encoding:'utf8',timeout:10000
    })
    assert.equal(p.status,code)
    assert.equal(code===2 ? p.stdout : p.stderr,'')
    assert.deepEqual(readdirSync(home),[])
    return code===2 ? p.stderr : p.stdout
  }
  return {...files,run}
}

test('English start, locale precedence, explicit language and no installation', t=>{
  const {run,cwd} = fixture(t)
  assert.match(run([]),/Share project rules/)
  assert.match(run(['--lang=zh-CN']),/管理项目规则/)
  assert.match(run(['-h'],0,{LANG:'zh_CN.UTF-8'}),/管理项目规则/)
  assert.match(run(['--help'],0,{LANG:'zh',LC_MESSAGES:'en'}),/Share project rules/)
  assert.match(run(['--help'],0,{LC_MESSAGES:'en',LC_ALL:'zh_CN'}),/管理项目规则/)
  assert.match(run(['verify'],0,{LC_ALL:'zh',ROAMLOOP_LANG:'en'}),/Returned 12 lines/)
  assert.match(run(['--lang','zh','verify'],0,{ROAMLOOP_LANG:'en'}),/实际返回 12 行/)
  assert.match(run(['verify','--lang=en'],0,{ROAMLOOP_LANG:'zh'}),/Returned 4 lines/)
  assert.equal(run(['--lang','zh','--version']),run(['--version']))
  assert.deepEqual(readdirSync(cwd),['.empty-home'])
})

test('passport preserves user text, sync bytes, withdrawal and literal option-like text',t=>{
  const {run,read,write} = fixture(t)
  assert.match(run(['passport','add','tone','Résumé 简洁','--hosts','codex','--lang','zh']),/先用/)
  const preview = run(['passport'])
  assert.match(preview,/No files changed/)
  assert.match(preview,/Résumé 简洁/)
  assert.match(run(['passport','sync']),/create +AGENTS.md/)
  const body = read('AGENTS.md')
  assert.match(run(['passport','sync','--lang=zh']),/不变 +AGENTS.md/)
  assert.equal(read('AGENTS.md'),body)
  write('AGENTS.md',body.replace('Résumé','Manual'))
  assert.match(run(['passport','revoke','tone','--lang','zh'],2),/撤回未完成.*AGENTS.md/)
  assert.equal(JSON.parse(run(['passport','revoke','tone','--json','--lang','zh'],2)).error.startsWith('Withdrawal incomplete'),true)
  write('AGENTS.md',body)
  assert.match(run(['passport','revoke','tone']),/Revoked tone/)
  assert.match(run(['passport','add','flag','--dry-run','--','--lang=zh']),/Preview only/)
})

test('localized X-Ray explanations and warnings, unchanged descriptions, no config secrets',t=>{
  const {run,write} = fixture(t)
  const secret = ['FIXTURE', 'DO_NOT_PRINT'].join('_')
  write('.claude/skills/read/SKILL.md','---\nname: read\ndescription: Read docs\nallowed-tools: Read Bash WebFetch *\ndisable-model-invocation: true\n---\n'+secret)
  write('.codex/commands/read.md','---\ndescription: open\n---')
  write('broken/SKILL.md','---\nname: broken')
  write('tools.json',{mcpServers:{server:{command:secret,args:[secret],env:{KEY:secret},
    url:secret,headers:{Authorization:secret},tools:[{name:'delete_page',description:'Gérer',
      annotations:{openWorldHint:true},inputSchema:{type:'object',default:secret}}]}}})
  const en = run(['xray'],3)
  assert.match(en,/Invoke manually.*Read docs.*read.*network.*run commands.*wildcard/i)
  assert.match(en,/Possible name conflict/)
  assert.match(en,/Warning .*unterminated frontmatter/)
  assert.match(en,/Gérer · may destroy data · may use the network/)
  assert.doesNotMatch(en,/\p{Script=Han}/u)
  const zh = run(['xray','--lang','zh'],3)
  assert.match(zh,/可能同名遮蔽/)
  assert.match(zh,/警告 .*未闭合/)
  const json = run(['xray','--json'],3)
  assert.equal(json,run(['xray','--lang','zh','--json'],3))
  assert.equal(JSON.parse(json).tools[0].effect,'可能破坏数据')
  for (const text of [en,zh,json]) assert(!text.includes(secret))
})

test('verify keeps exit codes and JSON across languages, including missing evidence',t=>{
  const {run} = fixture(t)
  for (const [name,code,reason] of [['pass',0,'符合'],['fail',1,'内容或顺序不符'],['missing',3,'缺少记录']]) {
    const args = ['verify','check',sample('case.v1'),sample(name)]
    assert(run([...args,'--lang','zh'],code).includes(reason))
    assert.doesNotMatch(run(args,code),/\p{Script=Han}/u)
    const json = run([...args,'--json'],code)
    assert.equal(json,run([...args,'--json','--lang=zh'],code))
  }
  assert.equal(run(['passport','--json']),run(['passport','--json','--lang=zh']))
})

test('invalid inputs fail before writes and never echo raw arguments or parser errors',t=>{
  const {run,write,cwd} = fixture(t)
  const privateValue = 'PRIVATE_FIXTURE'
  write('broken.json','{"token":"'+privateValue+'"')
  for (const args of [
    ['passport','add','tone',privateValue,'--lang','zz'],
    ['passport','add','tone',privateValue,'--lang','zh','--lang','en'],
    ['verify','--'+privateValue], ['verify','broken.json'],
    ['verify',privateValue+'.json'], ['xray',privateValue],
    ['verify','--lang'], ['passport','add','name',privateValue,'--ttl','oops','--dry-run']
  ]) {
    const text = run(args,2)
    const json = run([...args,'--json'],2)
    assert.deepEqual(Object.keys(JSON.parse(json)),['error'])
    assert(!(text+json).includes(privateValue))
  }
  assert.match(run(['verify','--lang','zh','broken.json'],2),/JSON 格式无效/)
  assert.match(run(['verify','--lang','zh','--unknown'],2),/未知选项/)
  assert(!readdirSync(cwd).includes('.roamloop'))
})
