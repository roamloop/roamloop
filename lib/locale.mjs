// Localization is display-only. Keep project files and machine reports independent of the locale.
export const safe = s=>s.replace(/[\p{Cc}\p{Cf}\u2028\u2029]/gu,' ')
export function language(explicit) {
  if (explicit !== undefined) {
    if (/^en(?:[-_](?:us|gb))?$/i.test(explicit)) return 'en'
    if (/^zh(?:[-_](?:cn|hans))?$/i.test(explicit)) return 'zh'
    return null
  }
  const {ROAMLOOP_LANG,LC_ALL,LC_MESSAGES,LANG} = process.env
  return /^zh(?:$|[-_.@])/i.test(ROAMLOOP_LANG || LC_ALL || LC_MESSAGES || LANG || '') ? 'zh' : 'en'
}

export function help(lang) {
  return lang === 'zh' ? `RoamLoop · 管理项目规则、检查工具配置、复核工具结果

  roamloop passport [preview]                      预览每个目标文件，不写入
  roamloop passport add ID "TEXT" [--ttl 7d] [--hosts claude,codex,cursor,openclaw]
  roamloop passport import FILE                    合并护照，撤回记录立即生效
  roamloop passport sync                           同步规则并清理过期项
  roamloop passport revoke ID                      永久停用该 ID，移除已部署的规则
  roamloop passport undo                           移除托管段，保留护照
  roamloop xray [DIR | FILE ...]                   检查技能、命令和 MCP 配置
  roamloop verify [demo]                           回放 Filesystem 12 → 4 行
  roamloop verify [check] CASE.json [RESULTS.json] 检查 case.v1 或旧版任务

先用 passport add 保存项目规则，再运行 passport preview 检查，最后用 passport sync 写入。
passport 写入命令支持 --dry-run。添加规则时可用 --hosts gemini 单独选择 Gemini。
--lang en|zh 切换语言，也可设置 ROAMLOOP_LANG。--json 保留原始字段和值。
退出码 0 成功或复现历史结果，1 不匹配，2 输入或操作错误，3 缺测或扫描不完整。` :
    `RoamLoop · Share project rules, inspect tools and check results

  roamloop passport [preview]                      Preview target files without writing
  roamloop passport add ID "TEXT" [--ttl 7d] [--hosts claude,codex,cursor,openclaw]
  roamloop passport import FILE                    Merge a passport and apply withdrawals
  roamloop passport sync                           Apply rules and remove expired ones
  roamloop passport revoke ID                      Retire this ID and remove its deployed rule
  roamloop passport undo                           Remove managed blocks and keep saved rules
  roamloop xray [DIR | FILE ...]                   Inspect skills, commands and MCP settings
  roamloop verify [demo]                           Replay the Filesystem example, 12 → 4 lines
  roamloop verify [check] CASE.json [RESULTS.json] Check a case.v1 suite or legacy tasks

Save a rule with passport add, inspect it with passport preview, then run passport sync.
Use --dry-run to preview passport writes. Use --hosts gemini on add for Gemini alone.
Select --lang en|zh or set ROAMLOOP_LANG. Use --json for the original machine output.
Exit codes  0 success or expected replay  1 mismatch  2 invalid input or operation failed
            3 missing observations or incomplete scan`
}

const changes = {unchanged:'不变',create:'新建',update:'更新',delete:'删除'}
export function showPassport(r,lang) {
  const zh = lang === 'zh'
  const ids = xs=>xs.join(', ') || (zh ? '无' : 'none')
  const status = r.dryRun ? (zh ? '仅预览，未写入' : 'Preview only. No files changed.') : (zh ? '完成' : 'Done')
  const lines = [`Passport · ${r.action} · ${status}`]
  if (r.sourceUnchanged) lines.push(zh ? '护照内容保持不变' : 'Saved rules stay in your passport.')
  else lines.push(zh ?
    `有效 ${ids(r.active)}   过期或未生效 ${ids(r.inactive)}   已撤回 ${ids(r.revoked)}` :
    `Active ${ids(r.active)}   Expired or pending ${ids(r.inactive)}   Revoked ${ids(r.revoked)}`)
  for (const t of r.targets ?? []) {
    lines.push('  '+(zh ? changes[t.change].padEnd(8) : t.change.padEnd(10))+t.file)
    for (const rule of t.preferences ?? []) {
      const expiry = rule.expiresAt ? (zh ? ' · 到期 ' : ' · expires ')+rule.expiresAt : ''
      lines.push('    '+rule.id+'  '+rule.text+expiry)
    }
  }
  if (r.next) {
    if (r.dryRun) lines.push(zh ? '去掉 --dry-run 再执行一次即可保存。' : 'Run again without --dry-run to save.')
    else lines.push(zh ? '先用 roamloop passport preview 检查，再用 roamloop passport sync 写入。' :
      'Review with roamloop passport preview. Apply with roamloop passport sync.')
  }
  if (r.action==='preview' && !r.active.length) lines.push(zh ?
    '试试 roamloop passport add style "回答时先给结论"' : 'Try roamloop passport add style "Lead with the conclusion"')
  return lines
}

// These keys come from the stable X-Ray report. Never translate text supplied by users.
const hints = {
  '读取':'read', '写入':'write', '联网':'network', '含通配符':'wildcard',
  '执行命令，可能读写或联网':'run commands (may read, write or use the network)',
  '可能破坏数据':'may destroy data', '可能写入':'may write', '可能读取':'may read', '作用未知':'unknown effect',
  '可能联网':'may use the network', '联网未知':'network access unknown'
}
const warnings = {
  '未闭合的 frontmatter':'unterminated frontmatter',
  '缺少名称或描述':'missing name or description',
  '无法读取':'cannot read file', '目录不可读':'cannot read directory',
  '格式不支持、不可读或超过 1 MiB，未解析':'skipped unreadable, unsupported or oversized file (limit 1 MiB)'
}
function warning(w) {
  const i = w.lastIndexOf(' · ')
  return i < 0 ? w : w.slice(0,i+3)+(warnings[w.slice(i+3)] ?? w.slice(i+3))
}
function explain(s) {
  const trigger = !s.positions.description && s.trigger==='未声明触发条件' ? 'No trigger declared' : s.trigger
  return (s.manual ? 'Invoke manually. ' : '')+trigger+' · Declared capabilities · '+
    (s.hints.map(h=>hints[h] ?? h).join(', ') || 'unknown')
}
export function showXray(r,lang) {
  const zh = lang === 'zh'
  const transport = {stdio:'标准流',network:'网络',unknown:'传输方式未知'}
  return [
    zh ? `X-Ray · ${r.skills.length} 个技能或命令 · ${r.servers.length} 个服务 · ${r.tools.length} 个工具` :
      `X-Ray · Skills and commands ${r.skills.length} · Servers ${r.servers.length} · Tools ${r.tools.length}`,
    ...r.skills.map(s=>{
      const kind = zh ? (s.kind==='command' ? '命令' : '技能') : s.kind
      return `  ${s.name} (${kind})  ${s.file}:${s.line}  ${zh ? s.explanation : explain(s)}`
    }),
    ...r.conflicts.map(c=>(zh ? '可能同名遮蔽  ' : 'Possible name conflict  ')+c.name+'  '+c.files.join(' ↔ ')),
    ...r.servers.map(s=>`  ${s.name}  ${zh ? transport[s.transport] : s.transport}  ${s.file}`),
    ...r.tools.map(t=>{
      const description = t.description || (zh ? '用途未声明' : 'No description')
      const effect = zh ? t.effect : hints[t.effect]
      const remote = zh ? t.remote : hints[t.remote]
      return `  ${t.server}/${t.name}  ${description} · ${effect} · ${remote} · ${t.schemaBytes ?? '?'} B`+
        (t.duplicateOf ? (zh ? '  定义重复于 ' : '  Same schema as ')+t.duplicateOf : '')
    }),
    ...r.risks.map(g=>(zh ? '可能破坏数据 ' : 'Potentially destructive ')+g.destructive.join(', ')+
      (zh ? '  同族工具 ' : '  Related tools ')+g.related.join(', ')),
    `Schema ${r.schemaBytes} B · ${zh ? '重复部分' : 'Duplicate schemas'} ${r.redundantBytes} B`,
    ...(r.servers.length && !r.tools.length ? [zh ? '未提供工具定义。可传入 tools/list JSON 快照。' :
      'No tool definitions found. Pass a tools/list JSON snapshot.'] : []),
    zh ? r.advice : 'Static scan only. Permissions, load order and actual calls are unknown. Review related delete tools. Schema sizes use compact UTF-8 JSON.',
    ...r.warnings.map(w=>zh ? '警告 '+w : 'Warning  '+warning(w))
  ]
}

const reasons = {
  'count':['Count differs','数量不符'], 'matches':['Matches','符合'], 'missing':['Missing observation','缺少记录'],
  'content-or-order':['Content or order differs','内容或顺序不符'],
  'order-or-membership':['Order or file list differs','排序或文件清单不符'],
  'unapproved-or-non-read-proposal':['Unapproved or non-read call','含未获允许或非只读的调用']
}
export function showVerify(r,lang) {
  const zh = lang === 'zh'
  if (r.mode === 'replay') {
    const arms = zh ? {names:'仅名称',trim:'精简定义',full:'完整定义'} :
      {names:'Names only',trim:'Short definitions',full:'Full definitions'}
    return [
      'Filesystem MCP '+r.version+(zh ? ' · 历史回放 · 只读最后四行' : ' · Recorded replay · Read only the last four lines'),
      ...r.comparison.map(c=>`  ${c.verdict}  ${Object.hasOwn(c.request.arguments,'tail')?'tail':'tail_lines'}=4`+
        (zh ? `  输入校验通过  实际返回 ${c.actual} 行` : `  Input schema passed  Returned ${c.actual} lines`)),
      zh ? '12 → 4  改用 tail=4，逐行核对内容和顺序。' : '12 → 4  Use tail=4. Check each line and its position.',
      r.summary.map(s=>arms[s.arm]+' '+s.passed+'/'+s.total).join('  ')+(zh ? '  对照 4/4' : '  Controls 4/4'),
      zh ? '两题 × 中英 × 三种提示。合成文件，未发起新调用。' :
        'Two tasks × two languages × three prompts. Synthetic files. No new tool calls.'
    ]
  }
  return [r.verdict,...r.rows.flatMap(t=>t.checks.map(c=>{
    const detail = reasons[c.reason][Number(zh)]
    const reason = c.verdict==='FAIL' ? detail+' ['+c.reason+']' : detail
    const expected = c.rule==='readOnly' ? (zh ? '违规数，预期 ' : 'violations expected ') : (zh ? '预期 ' : 'expected ')
    return `${c.verdict.padEnd(8)} ${t.id} · ${c.rule} · ${reason} · ${expected}${c.expected}${zh ? '，实际 ' : ' got '}${c.actual ?? '?'}`
  }))]
}

const messages = new Map(Object.entries({
  'Use --lang en or --lang zh':'请用 --lang en 或 --lang zh 选择语言',
  'Repeated option':'同一选项只能指定一次',
  'Unsupported flag':'此命令不支持该选项，请查看 --help',
  'Unknown command. Use roamloop --help':'未知命令，请查看 roamloop --help',
  'Unknown option. See --help':'未知选项，请查看 --help',
  'Invalid or missing option value. See --help':'选项值无效或缺失，请查看 --help',
  'Expected case.v1.json [results.json]':'请提供 case.v1.json 和可选的 results.json',
  'Invalid input':'输入无效',
  'Invalid JSON':'JSON 格式无效',
  'Invalid text':'文本格式无效',
  'Expected regular file ≤1 MiB':'需要不超过 1 MiB 的普通文件',
  'File or directory not found':'找不到文件或目录',
  'Cannot access file or directory':'无法访问文件或目录',
  'Expected UTF-8 text':'需要 UTF-8 文本',
  'Operation failed. Check the inputs and file permissions.':'操作失败，请检查输入和文件权限。',
  'Invalid passport v1':'护照格式无效，需要 v1',
  'Invalid, duplicate or unapproved rule':'规则无效、重复或未经确认',
  'Use a positive TTL such as 30m or 7d':'有效期必须是正数，例如 30m 或 7d',
  'Invalid revocation ledger':'撤回记录无效',
  'ID used or revoked. Choose a new ID.':'该 ID 已使用或撤回，请选择新 ID。',
  'Expected rule ID':'请提供有效的规则 ID',
  'Invalid passport arguments. See --help':'护照参数无效，请查看 --help',
  'Use --ttl and --hosts with add':'只有 add 支持 --ttl 和 --hosts',
  'Passport busy. Check .roamloop/passport.lock':'护照正在使用，请检查 .roamloop/passport.lock',
  'Explicit root must not be a symlink':'指定的扫描路径不能是符号链接',
  'Scan limit reached. Select a smaller directory.':'已达到扫描上限，请选择较小的目录。',
  'Expected a directory, SKILL.md, command, MCP JSON or Codex config.toml':
    '请指定目录、SKILL.md、命令文件、MCP JSON 或 Codex config.toml',
  'Invalid case.v1 input':'case.v1 输入无效',
  'Invalid or duplicate ID':'ID 无效或重复',
  'Unknown rule':'未知判据',
  'Provide results only once':'请只提供一份结果',
  'Empty suite':'没有可检查的用例',
  'Unknown result ID or invalid result':'结果 ID 未知或结果无效',
  'Recorded response mismatch':'回执与记录不一致',
  'Replay diverged from recorded baseline':'回放结果偏离历史基线'
}))
const prefixes = [
  ['Ambiguous managed markers in ', '托管标记不唯一，检查 '],
  ['Modified Cursor frontmatter: ', 'Cursor 文件头已修改，请检查 '],
  ['Reserved Cursor file already exists: ', 'Cursor 保留文件已存在，请检查 '],
  ['Rules exceed 16 KiB for ', '规则超过 16 KiB，检查宿主 '],
  ['Conflicting rule: ', '规则冲突，检查 ID '],
  ['Refusing non-directory or symlink: ', '路径不是目录或为符号链接，检查 '],
  ['Concurrent edit: ', '检测到并发修改，请检查 '],
  ['Output too large: ', '输出文件过大，请检查 '],
  ['Unexpected fields in ', '判据包含多余字段，请检查 ']
]
// Errors can include raw argv, file contents, absolute paths and OS diagnostics.
// Only retain known messages and the managed filenames needed for recovery.
export function diagnostic(error,lang) {
  const zh = lang==='zh'
  const translate = key => zh ? messages.get(key) : key
  const msg = error.message ?? ''
  const codes = {
    ERR_PARSE_ARGS_UNKNOWN_OPTION:'Unknown option. See --help',
    ERR_PARSE_ARGS_INVALID_OPTION_VALUE:'Invalid or missing option value. See --help',
    ERR_ENCODING_INVALID_ENCODED_DATA:'Expected UTF-8 text',
    ENOENT:'File or directory not found', ENOTDIR:'File or directory not found',
    EACCES:'Cannot access file or directory', EPERM:'Cannot access file or directory'
  }
  const incomplete = 'Withdrawal incomplete. Check ledger and retry revoke after resolving: '
  if (msg.startsWith(incomplete)) return (zh ? '撤回未完成。请检查撤回记录，解决问题后重新执行 revoke。' : incomplete)+
    diagnostic({message:msg.slice(incomplete.length)},lang)
  const rollback = '. Inspect partial rollback: '
  if (msg.includes(rollback)) return zh ? '回滚不完整，请检查护照和各宿主的项目文件。' :
    'Partial rollback. Inspect the passport and host files.'
  if (Object.hasOwn(codes,error.code)) return translate(codes[error.code])
  if (messages.has(msg)) return translate(msg)
  for (const key of ['Invalid JSON','Invalid text','Expected regular file ≤1 MiB']) {
    if (msg.startsWith(key+': ')) {
      const file = msg.slice(key.length+2)
      const internal = /^(?:\.roamloop\/(?:passport|revoked)\.json|(?:AGENTS|CLAUDE|MEMORY|GEMINI)\.md|\.cursor\/rules\/roamloop\.mdc)$/
      return translate(key)+(internal.test(file) ? ' · '+file : '')
    }
  }
  const modified = /^Modified or ambiguous managed block in (\S+)\. Resolve it before syncing\.$/.exec(msg)
  if (modified) return zh ? '托管段已修改或不唯一，请先解决冲突再同步文件 '+modified[1] : msg
  for (const [prefix,translated] of prefixes) {
    if (msg.startsWith(prefix)) return zh ? translated+msg.slice(prefix.length) : msg
  }
  return translate('Operation failed. Check the inputs and file permissions.')
}
