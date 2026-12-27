#!/usr/bin/env node
import {parseArgs} from 'node:util'
import {passport} from './lib/passport.mjs'
import {xray} from './lib/xray.mjs'
import {json, need} from './lib/io.mjs'
import './check/engine.js'

const help = `RoamLoop · 本地项目习惯、工具诊断、回归验收

  roamloop passport [preview]                     只预览，不写文件
  roamloop passport add ID "TEXT" [--ttl 7d] [--hosts claude,codex,cursor,openclaw]
  roamloop passport import FILE                    合并项目护照，随后预览并同步
  roamloop passport sync                           更新托管段，清理过期项
  roamloop passport revoke ID                      永久撤回 ID 并同步
  roamloop passport undo                           移除托管段，保留护照
  roamloop xray [DIR | FILE ...]                   检查 Skill、命令与 MCP 配置
  roamloop verify [demo]                           回放 Filesystem 12 → 4
  roamloop verify [check] CASE.json [RESULTS.json] 检查 case.v1 或旧任务对

使用 --json 输出结构化结果。passport 支持 --dry-run 和可选 gemini 宿主。
退出码 0 成功或复现预期基线，1 不匹配，2 输入或操作错误，3 缺测或扫描不完整。`

function verify(args) {
  if (!args.length || args.length === 1 && args[0] === 'demo') {
    return RoamLoop.replay(json(new URL('./replay.json',import.meta.url)))
  }
  if (args[0] === 'check') args.shift()
  need(args.length === 1 || args.length === 2, 'Expected case.v1.json [results.json]')
  const report = RoamLoop.grade(...args.map(json))
  process.exitCode = {PASS:0, FAIL:1, UNKNOWN:3}[report.verdict]
  return report
}

function showPassport(r) {
  const lines = [`Passport · ${r.action} · ${r.dryRun ? '仅预览' : '完成'}`,
    r.sourceUnchanged ? '护照内容保持不变' : '有效 '+(r.active.join(', ')||'无')+'   过期或未生效 '+(r.inactive.join(', ')||'无')+'   撤回 '+(r.revoked.join(', ')||'无')]
  for (const t of r.targets ?? []) {
    lines.push('  '+t.change.padEnd(10)+t.file)
    for (const rule of t.preferences ?? []) lines.push('    '+rule.id+'  '+rule.text+(rule.expiresAt?' · '+rule.expiresAt:''))
  }
  if (r.next) lines.push(r.next)
  if (r.action==='preview' && !r.active.length) lines.push('试试 roamloop passport add style "回答时先给结论"')
  return lines
}
function showXray(r) {
  return [
    `X-Ray · ${r.skills.length} 个技能或命令 · ${r.servers.length} 个服务 · ${r.tools.length} 个工具`,
    ...r.skills.map(s=>`  ${s.name} (${s.kind})  ${s.file}:${s.line}  ${s.explanation}`),
    ...r.conflicts.map(c=>'可能同名遮蔽  '+c.name+'  '+c.files.join(' ↔ ')),
    ...r.servers.map(s=>`  ${s.name}  ${s.transport}  ${s.file}`),
    ...r.tools.map(t=>`  ${t.server}/${t.name}  ${t.description ?? '用途未声明'} · ${t.effect} · ${t.remote} · ${t.schemaBytes ?? '?'} B`+
      (t.duplicateOf?'  与 '+t.duplicateOf+' 重复':'')),
    ...r.risks.map(g=>'破坏性操作 '+g.destructive.join(', ')+'  同族 '+g.related.join(', ')),
    `Schema ${r.schemaBytes} B · 可复核的重复部分 ${r.redundantBytes} B`,
    ...(r.servers.length && !r.tools.length ? ['未提供工具定义。可传入 tools/list JSON 快照。']:[]),
    r.advice,...r.warnings.map(w=>'警告 '+w)
  ]
}
function showVerify(r) {
  if (r.mode === 'replay') return [
    'Filesystem MCP '+r.version+' · 历史回放 · 只读最后四行',
    ...r.comparison.map(c=>`  ${c.verdict}  ${Object.hasOwn(c.request.arguments,'tail')?'tail':'tail_lines'}=4  Schema 通过  实际返回 ${c.actual} 行`),
    '12 → 4  改用 tail=4，逐行核对内容和顺序。',
    r.summary.map(s=>s.arm+' '+s.passed+'/'+s.total).join('  ')+'  controls 4/4',
    '两题 × 中英 × 三种提示。合成文件，未发起新调用。'
  ]
  return [r.verdict,...r.rows.flatMap(t=>t.checks.map(c=>
    `${c.verdict.padEnd(8)} ${t.id} · ${c.rule} · ${c.reason} · expected ${c.expected} got ${c.actual ?? '?'}`))]
}
const safe = s=>s.replace(/[\p{Cc}\p{Cf}]/gu,' ')
const argv = process.argv.slice(2)
try {
  const bool = {type:'boolean',multiple:false}
  const str = {type:'string'}
  const {values,positionals:[command,...args],tokens} = parseArgs({args:argv,allowPositionals:true,tokens:true,
    options:{json:bool,help:{...bool,short:'h'},version:{...bool,short:'v'},'dry-run':bool,ttl:str,hosts:str}})
  const flags = tokens.filter(t=>t.kind === 'option').map(t=>t.name)
  need(new Set(flags).size === flags.length,'Repeated option')
  if (values.help || !argv.length) console.log(help)
  else if (values.version) console.log(json(new URL('./package.json',import.meta.url)).version)
  else {
    need(command === 'passport' || flags.every(k=>k === 'json'),'Unsupported flag')
    const run = new Map([['passport',[passport,showPassport]],['xray',[xray,showXray]],['verify',[verify,showVerify]]])
    need(run.has(command),'Unknown command. Use roamloop --help')
    const [call,format] = run.get(command)
    const report = call(args,values)
    if (report.warnings?.length) process.exitCode = 3
    console.log(values.json ? JSON.stringify(report) : format(report).map(safe).join('\n'))
  }
} catch (error) {
  const msg = safe(error.message)
  console.error(argv.includes('--json') ? JSON.stringify({error:msg}) : 'RoamLoop · '+msg)
  process.exitCode = 2
}
