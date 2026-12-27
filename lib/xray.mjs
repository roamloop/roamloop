import fs from 'node:fs'
import path from 'node:path'
import {json, read, need, plain} from './io.mjs'

const ignored = new Set(['node_modules','vendor','dist','build','target','__pycache__','coverage'])
const hidden = new Set(['.claude','.codex','.agents','.openclaw','.cursor','.gemini','.vscode'])
const configs = /^(?:\.?mcp(?:[.-]tools)?|tools(?:[.-]list)?|settings(?:\.local)?|openclaw|\.claude|\.cursor-mcp|claude_desktop_config)\.json$/i
const clean = s => String(s).replace(/[\p{Cc}\p{Cf}]/gu,' ').trim().slice(0,1024)
const unquote = s => s.trim().replace(/^(['"])(.*)\1$/, '$2')

function skill(file, content, command, warnings) {
  const lines = content.replace(/^\uFEFF/,'').split(/\r?\n/)
  const stop = lines[0]?.trim() === '---' ? lines.findIndex((s,i)=>i>0 && s.trim()==='---') : 0
  if (stop < 0) warnings.push(file + ' · 未闭合的 frontmatter')
  const values = new Map(), positions = {}
  for (let i=1;i<stop;i++) {
    const m = /^([\w-]+):\s*(.*)$/.exec(lines[i])
    if (!m || !['name','description','allowed-tools','tools','disable-model-invocation'].includes(m[1])) continue
    positions[m[1]] = i+1
    let value = m[2]
    if (/^[|>][-+]?\s*$/.test(value) || !value) value = ''
    while (i+1 < stop && /^(?:\s|$)/.test(lines[i+1])) value += ' '+lines[++i].trim().replace(/^- /,'')
    values.set(m[1],clean(unquote(value)))
  }
  const fallback = command ? path.basename(file,'.md') : path.basename(path.resolve(path.dirname(file)))
  const name = values.get('name') || fallback
  const trigger = values.get('description') || '未声明触发条件'
  const tools = values.get('allowed-tools') || values.get('tools') || ''
  const hints = []
  if (/\b(read|glob|grep|cat|list|read_file)\b/i.test(tools)) hints.push('读取')
  if (/\b(write|edit|multiedit|delete|write_file|notebookedit)\b/i.test(tools)) hints.push('写入')
  if (/\b(webfetch|websearch|curl|fetch|wget|http)\b/i.test(tools)) hints.push('联网')
  if (/\b(bash|powershell|shell|exec|terminal)\b/i.test(tools)) hints.push('执行命令，可能读写或联网')
  if (tools.includes('*')) hints.push('含通配符')
  const manual = values.get('disable-model-invocation') === 'true'
  if (!command && (!values.get('name') || !values.get('description'))) warnings.push(file + ' · 缺少名称或描述')
  return {kind:command?'command':'skill',name,file,line:positions.name ?? 1,positions,trigger,manual,
    declaredTools:tools || null,hints,granted:'unknown',observed:'unknown',
    explanation:(manual?'需手动调用。':'') + trigger + ' · 声明能力线索：' + (hints.join('、') || '未知')}
}

function canonical(value, depth = 0) {
  need(depth <= 64, 'Schema too deep')
  if (Array.isArray(value)) return value.map(v=>canonical(v,depth+1))
  if (!plain(value)) return value
  return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k],depth+1)]))
}
function inspectTool(t,server,file) {
  need(plain(t) && typeof t.name === 'string' && t.name.trim(), 'Expected tool name')
  const schema = t.inputSchema ?? t.input_schema ?? t.parameters
  need(schema === undefined || plain(schema),'Invalid schema')
  const key = schema ? JSON.stringify(canonical(schema)) : null
  const words = t.name.replace(/([a-z])([A-Z])/g,'$1_$2').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  const destructive = t.annotations?.destructiveHint === true || words.some(w=>/^(delete|remove|drop|destroy|purge|truncate|erase|clear|wipe|reset)$/.test(w))
  const writes = words.some(w=>/^(put|write|create|send|update|set|edit|append|post|save|modify)$/.test(w))
  const reads = words.some(w=>/^(get|read|list|search|find|fetch|view|show)$/.test(w))
  const effect = destructive ? '可能破坏数据' : writes ? '可能写入' : reads || t.annotations?.readOnlyHint ? '可能读取' : '作用未知'
  const remote = t.annotations?.openWorldHint === true ? '可能联网' : '联网未知'
  return {file,server,name:clean(t.name),description:typeof t.description === 'string' ? clean(t.description) : null,
    effect,remote,destructive,family:words.at(-1),schemaBytes:key === null ? null : Buffer.byteLength(key),key}
}

function mcp(file,toml) {
  const servers = [], tools = []
  if (toml) {
    for (const [i,line] of read(file).split(/\r?\n/).entries()) {
      const m = /^\s*\[mcp_servers\.(?:"([^"]+)"|'([^']+)'|([\w-]+))\]/.exec(line)
      if (m) servers.push({file,name:clean(m[1]||m[2]||m[3]),line:i+1,transport:'unknown'})
    }
    return {servers,tools}
  }
  const data = json(file)
  need(plain(data) || Array.isArray(data))
  const config = data.mcpServers ?? data.mcp?.servers ?? data.servers ?? {}
  need(plain(config))
  function collect(list, server) {
    if (!Array.isArray(list)) return
    for (const t of list) tools.push(inspectTool(t,server,file))
  }
  for (const [name,v] of Object.entries(config)) {
    need(plain(v))
    servers.push({name:clean(name),file,transport:v.url || v.serverUrl ? 'network' : v.command ? 'stdio' : 'unknown'})
    collect(v.tools, clean(name))
  }
  collect(Array.isArray(data) ? data : data.result?.tools ?? data.tools,'snapshot')
  return {servers,tools}
}

export function xray(roots) {
  const skills = [], servers = [], tools = [], warnings = [], visited = new Set()
  let count=0, scanned=0
  function walk(p, depth) {
    if (++count > 50000 || depth > 32 || scanned > 2000) throw new Error('Scan limit reached. Select a smaller directory.')
    let stat
    try { stat = fs.lstatSync(p) }
    catch (error) {
      if (!depth) throw error
      warnings.push(p + ' · 无法读取')
      return
    }
    if (stat.isSymbolicLink()) {
      if (!depth) throw new Error('Explicit root must not be a symlink')
      return
    }
    const abs = path.resolve(p)
    if (visited.has(abs)) return
    visited.add(abs)
    const file = path.relative(process.cwd(),abs) || '.'
    if (stat.isDirectory()) {
      let entries
      try { entries = fs.readdirSync(p,{withFileTypes:true}) }
      catch (error) {
        if (!depth) throw error
        warnings.push(file+' · 目录不可读')
        return
      }
      for (const ent of entries.sort((a,b)=>a.name.localeCompare(b.name,'en'))) {
        if (ent.isSymbolicLink() || ent.isDirectory() && (ignored.has(ent.name) || ent.name.startsWith('.') && !hidden.has(ent.name))) continue
        walk(path.join(p,ent.name),depth+1)
      }
      return
    }
    const base = path.basename(file)
    const command = /[\\/]commands[\\/].+\.md$/i.test(abs)
    const toml = base === 'config.toml' && (abs.split(path.sep).includes('.codex') || !depth)
    const isSkill = base.toUpperCase() === 'SKILL.MD'
    if (!(command || isSkill || toml || configs.test(base) || !depth && base.endsWith('.json'))) {
      need(depth, 'Expected a directory, SKILL.md, command, MCP JSON or Codex config.toml')
      return
    }
    scanned++
    try {
      if (isSkill || command) skills.push(skill(file,read(file),command && !isSkill,warnings))
      else {
        const report = mcp(file,toml)
        servers.push(...report.servers)
        tools.push(...report.tools)
      }
    } catch { warnings.push(file+' · 格式不支持、不可读或超过 1 MiB，未解析') }
  }
  for (const root of roots.length ? roots : ['.']) walk(root,0)
  const names = new Map(), schemas = new Map(), families = new Map()
  for (const s of skills) {
    const k = s.name.normalize('NFKC').toLowerCase()
    if (!names.has(k)) names.set(k,[])
    names.get(k).push(s.file + ':' + s.line)
  }
  const conflicts = [...names].filter(([,files])=>files.length>1).map(([name,files])=>({name,files}))
  let schemaBytes=0, redundantBytes=0
  for (const t of tools) {
    const {key} = t
    delete t.key
    if (key) {
      schemaBytes += t.schemaBytes
      if (schemas.has(key)) {
        redundantBytes += t.schemaBytes
        t.duplicateOf = schemas.get(key)
      } else schemas.set(key,t.file+'#'+t.server+'/'+t.name)
    }
    if (!families.has(t.family)) families.set(t.family,[])
    families.get(t.family).push(t)
  }
  const risks = [...families].filter(([,group])=>group.some(t=>t.destructive)).map(([family,group])=>({
    family,destructive:group.filter(t=>t.destructive).map(t=>t.name),related:group.map(t=>t.name)
  }))
  return {scanned,skills,conflicts,servers,tools,risks,schemaBytes,redundantBytes,warnings,
    advice:'静态线索，实际授权、加载顺序和调用未知。按任务只暴露必要工具，先核对同族删除操作。重复字节按紧凑 UTF-8 Schema 计算。'}
}
