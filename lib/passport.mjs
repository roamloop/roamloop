import fs from 'node:fs'
import { createHash } from 'node:crypto'
import { isDeepStrictEqual } from 'node:util'
import { commit, encode, json, need, parents, parse, plain, snapshot } from './io.mjs'

const paths = {
  claude:'CLAUDE.md', codex:'AGENTS.md', cursor:'.cursor/rules/roamloop.mdc',
  openclaw:'MEMORY.md', gemini:'GEMINI.md'
}
const store = '.roamloop/passport.json'
const ledger = '.roamloop/revoked.json'
const lock = '.roamloop/passport.lock'
const prefix = '<!-- roamloop:'
const end = prefix + 'end -->'
const cursorHeader = '---\ndescription: RoamLoop project preferences\nalwaysApply: true\n---\n'
const hash = text => createHash('sha256').update(text).digest('hex')
const idOK = id => typeof id === 'string' && /^[a-zA-Z0-9][\w.-]{0,63}$/.test(id)
const timeOK = t => typeof t === 'string' && Number.isFinite(Date.parse(t)) && new Date(t).toISOString() === t
const empty = () => ({version:1, rules:[], revoked:[]})
function validate(data) {
  need(plain(data) && data.version === 1 && Array.isArray(data.rules) && Array.isArray(data.revoked)
    && data.revoked.every(idOK) && Object.keys(data).length === 3, 'Invalid passport v1')
  const ids = new Set()
  for (const r of data.rules) {
    need(plain(r) && idOK(r.id) && !ids.has(r.id) && typeof r.text === 'string' && r.text.trim()
      && r.text.length <= 1024 && !/[\p{Cc}\u2028\u2029]/u.test(r.text) && !r.text.includes(prefix)
      && timeOK(r.createdAt) && (r.expiresAt === null || timeOK(r.expiresAt) && r.expiresAt > r.createdAt)
      && Array.isArray(r.hosts) && r.hosts.length && r.hosts.every(h => typeof h === 'string' && Object.hasOwn(paths,h))
      && r.scope === 'project' && r.source === 'user' && r.consent === true && Object.keys(r).length === 8,
      'Invalid, duplicate or unapproved rule')
    ids.add(r.id)
  }
  return data
}
function makeRule([id,text], {ttl,hosts}, now) {
  let expiresAt = null
  if (ttl !== undefined) {
    const match = /^([1-9]\d{0,6})([smhd])$/.exec(ttl)
    need(match, 'Use a positive TTL such as 30m or 7d')
    expiresAt = new Date(now + Number(match[1]) * {s:1000,m:60000,h:3600000,d:86400000}[match[2]]).toISOString()
  }
  return {id,text,createdAt:new Date(now).toISOString(), expiresAt,
    hosts:(hosts ?? 'claude,codex,cursor,openclaw').split(','), scope:'project', source:'user', consent:true}
}

// The separator belongs to RoamLoop. Removing our block restores even a missing final newline.
function ruleLine(r) {
  return '- ' + r.text + (r.expiresAt ? ' (until ' + r.expiresAt + ')' : '')
}
function render(before, host, rules) {
  const file = paths[host]
  const text = before ?? ''
  const nl = text.includes('\r\n') ? '\r\n' : '\n'
  const header = host === 'cursor' ? cursorHeader.replaceAll('\n',nl) : ''
  let left = text, right = '', created = before === null
  if (text.includes(prefix)) {
    need(text.split(prefix).length === 3, 'Ambiguous managed markers in ' + file)
    const match = /<!-- roamloop:begin ([01]) ([a-f0-9]{64}) -->\r?\n([\s\S]*?)<!-- roamloop:end -->(?:\r?\n|$)/.exec(text)
    need(match && hash(match[3]) === match[2],
      `Modified or ambiguous managed block in ${file}. Resolve it before syncing.`)
    created = match[1] === '1'
    left = text.slice(0,match.index)
    right = text.slice(match.index + match[0].length)
    if (created && header) {
      need(left.startsWith(header), 'Modified Cursor frontmatter: ' + file)
      left = left.slice(header.length)
    } else if (!created) left = left.replace(/\r?\n$/, '')
  } else if (header && before !== null && rules.length) {
    throw new Error(`Reserved Cursor file already exists: ${file}`)
  }
  if (!rules.length) return created && !left && !right ? null : left + right
  const body = rules.map(r => ruleLine(r) + nl).join('')
  need(Buffer.byteLength(body) <= 16384, 'Rules exceed 16 KiB for ' + host)
  const start = prefix + 'begin ' + Number(created) + ' ' + hash(body) + ' -->'
  return (created ? header + left : left + nl) + start + nl + body + end + nl + right
}

function execute(action, args, options) {
  const now = Date.now()
  // Removing the projections must also work if the source is corrupt.
  const old = action === 'undo' ? null : snapshot(store), prior = action === 'undo' ? null : snapshot(ledger)
  const data = old === null ? empty() : validate(parse(old,store))
  const saved = prior === null ? [] : parse(prior,ledger)
  need(Array.isArray(saved) && saved.every(idOK), 'Invalid revocation ledger')
  const revoked = new Set([...saved,...data.revoked])
  if (action === 'add') {
    const rule = makeRule(args,options,now)
    need(!revoked.has(rule.id) && !data.rules.some(r => r.id === rule.id), 'ID used or revoked. Choose a new ID.')
    data.rules.push(rule)
    validate(data)
  }
  if (action === 'revoke') {
    need(idOK(args[0]), 'Expected rule ID')
    revoked.add(args[0])
  }
  if (action === 'import') {
    const byId = new Map(data.rules.map(r=>[r.id,r]))
    const other = validate(json(args[0]))
    for (const id of other.revoked) revoked.add(id)
    for (const r of other.rules) {
      if (revoked.has(r.id)) continue
      const local = byId.get(r.id)
      need(!local || isDeepStrictEqual(local,r), 'Conflicting rule: ' + r.id)
      if (!local) data.rules.push(r)
    }
  }
  data.revoked = [...revoked].sort()
  data.rules = data.rules.filter(r => !revoked.has(r.id))
  const active = data.rules.filter(r => Date.parse(r.createdAt) <= now && (!r.expiresAt || Date.parse(r.expiresAt) > now))
  const activeSet = new Set(active)
  const dryRun = action === 'preview' || options['dry-run'] === true
  const result = action === 'undo' ? {action,dryRun,sourceUnchanged:true} : {action,dryRun,active:active.map(r=>r.id), inactive:data.rules.filter(r=>!activeSet.has(r)).map(r=>r.id),revoked:data.revoked}
  const state = []
  if (old !== null || data.rules.length || revoked.size) state.push({file:store,before:old,after:encode(data)})
  if (revoked.size) state.push({file:ledger,before:prior,after:encode(data.revoked)})
  // A failed host update must never undo a recorded withdrawal.
  if (!dryRun && action !== 'undo') commit(state)
  if (action === 'add' || action === 'import') {
    result.next = 'roamloop passport preview && roamloop passport sync'
    if (!dryRun && (action === 'add' || !revoked.size)) return result
  }
  const changes = []
  result.targets = []
  for (const [host,file] of Object.entries(paths)) {
    const before = snapshot(file)
    let rules = action === 'undo' ? [] : active.filter(r => r.hosts.includes(host))
    // Withdrawals may remove deployed rules but must never publish other staged rules.
    if (action === 'revoke' || action === 'import' && !dryRun) {
      const lines = new Set(before?.split(prefix + 'begin ')[1]?.split(end)[0].split(/\r?\n/))
      rules = rules.filter(r => lines.has(ruleLine(r)))
    }
    if (!rules.length && !before?.includes(prefix) && host === 'gemini') continue
    const after = render(before,host,rules)
    changes.push({file,before,after})
    const change = before === after ? 'unchanged' : before === null ? 'create' : after === null ? 'delete' : 'update'
    result.targets.push({host,file,change,rules:rules.map(r=>r.id),...(dryRun ? {preferences:rules.map(({id,text,expiresAt})=>({id,text,expiresAt}))} : {})})
  }
  if (!dryRun) commit(changes)
  return result
}
export function passport([action='preview', ...args], options) {
  const counts = {preview:0,add:2,sync:0,revoke:1,undo:0,import:1}
  need(Object.hasOwn(counts,action) && args.length === counts[action], 'Invalid passport arguments. See --help')
  need(action === 'add' || (options.ttl === undefined && options.hosts === undefined), 'Use --ttl and --hosts with add')
  if (action === 'preview' || options['dry-run']) return execute(action,args,options)
  parents(lock,true)
  try { fs.mkdirSync(lock) }
  catch { throw new Error('Passport busy. Check ' + lock) }
  try { return execute(action,args,options) }
  catch (error) {
    if (action === 'revoke') throw new Error('Withdrawal incomplete. Check ledger and retry revoke after resolving: ' + error.message)
    throw error
  } finally { fs.rmdirSync(lock) }
}
