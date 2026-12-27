'use strict';

const fs = require('node:fs/promises');
const path = require('node:path');
const { spawn } = require('node:child_process');
const engine = require('../src/engine.cjs');
const { validate, InputError } = require('../src/validate.cjs');
const Relay = engine('A03', 'core.js');
const Ledger = engine('A17', 'memory.js');
const Portable = engine('A17', 'portable.js');

const str = (maxLength, description) => ({ type: 'string', minLength: 1, maxLength, description });
const choices = (values, description) => ({ type: 'string', enum: values, description });
const object = (properties, required = []) => ({
  type: 'object', properties, required, additionalProperties: false
});
const lang = choices(['zh', 'en'], 'Report language, default zh. 原文不翻译。');
const date = str(32, 'ISO 8601 with Z or an explicit offset. 须带时区。');
const localOnly = /私密|不公开|仅限本地|内部代号|机密|保密|\b(?:private|confidential|local[ -]only|do not share|don['’]t share)\b/i;
const blocked = s => localOnly.test(s.normalize('NFKC')) || Portable.risky(s);

function fail(message) { throw new InputError(message); }
function checked(definition, run) {
  return { ...definition, invoke(args, ctx) {
    validate(definition.inputSchema, args);
    return run(args, ctx);
  } };
}

// A03 understands textual privacy labels. Preserve explicit privacy flags
// from JSON messages before the extracted ledger loses that metadata.
function parseTranscript(transcript) {
  const doc = Relay.parse(transcript);
  if (!/^\s*(?:\{|\[\s*(?:\{|["\[]|\]))/.test(transcript)) return doc;
  let raw = JSON.parse(transcript.trim());
  if (Array.isArray(raw) && raw.length === 1 && (raw[0]?.messages || raw[0]?.mapping))
    raw = raw[0];
  const turns = Object.values(raw.mapping ?? raw.nodes ?? raw.messages ?? raw);
  for (const [index, turn] of turns.entries()) {
    const node = doc.nodes[index];
    if (node.raw && (raw.private === true || turn.private === true || turn.message?.private === true))
      node.raw = '[private] ' + node.raw;
  }
  return doc;
}

// Normalize only whole, explicit English withdrawal instructions. Leave quoted
// speech, assistant suggestions, scope tags and actual task wording intact.
function normalizeWithdrawal(node) {
  if (node.role !== 'user') return;
  const [, tag = '', body] = /^((?:\[[^\]\n]+\]|【[^】\n]+】)\s*)?([\s\S]*)$/.exec(node.raw);
  const text = body.replace(/^please\s+/i, '').replace(/[.!]$/, '').trim();
  const verb = '(?:cancel|retract|withdraw|undo|revert)';
  if (new RegExp('^' + verb + ' (?:that|it|(?:the |my )?(?:previous|last|prior) (?:message|instruction|request|change))$', 'i').test(text))
    node.raw = tag + '撤回上一条';
  else if (new RegExp('^' + verb + ' (?:everything|all(?: (?:requests|changes|instructions))?)$', 'i').test(text))
    node.raw = tag + '全部撤回';
  else if (/^(?:withdraw|retract|cancel|undo|revert)$/i.test(text))
    node.raw = tag + '撤回';
  else if (/^(?:withdraw|retract) [^\n.!?]+$/i.test(text))
    node.raw = tag + text.replace(/^\w+ /, 'Cancel ');
  else if (/^(?:do not|don['’]t|never) share (?:that|it|(?:my |the )?(?:previous|last) (?:message|request))$/i.test(text))
    node.raw = tag + '上一条不要外发';
}

// Only confirmed operations and constraints retain wording. Keep A03 ids and
// forward links for the local review, including the reason to revisit a turn.
function safeDecision(row, en) {
  const actionable = row.state === 'active' || row.state === 'guard';
  if (actionable && row.target !== '私密内容' && !blocked(row.text) && !blocked(row.scope))
    return row;
  const guard = row.state === 'guard';
  return {
    ...row, state: row.state === 'active' ? 'pending' : row.state,
    scope: '本任务', target: '已移除',
    text: guard ? (en ? 'Keep restricted material local' : '私密内容不得外发')
                : (en ? '[wording omitted]' : '（内容已移除）'),
    reason: en ? 'Review the original turn locally' : '请在本地核对原句'
  };
}

function englishBrief(rows) {
  const labels = { active: 'Next', guard: 'Constraint', pending: 'Confirm first',
    paused: 'Paused', verify: 'Verify', done: 'Completed' };
  const latest = rows.findLast(row => row.state === 'active');
  const ordered = latest ? [latest] : [];
  for (const state of ['guard', 'pending', 'active', 'paused', 'verify', 'done'])
    ordered.push(...rows.filter(row => row !== latest && row.state === state).reverse());
  const lines = ordered.map(row => {
    const scope = row.scope === '本任务' ? '' : '[' + row.scope + '] ';
    return labels[row.state] + '  ' + scope + row.text + ' ' + Relay.idRef(row);
  });
  if (!latest) lines.unshift('Confirm the next step before acting.');
  const suffix = 'Read the appendix before acting.';
  const main = [], extra = [];
  let space = 600;
  for (const line of lines) {
    const cost = Relay.chars(line) + 1;
    if (cost + Relay.chars(suffix) <= space) {
      main.push(line);
      space -= cost;
    } else extra.push(line);
  }
  if (extra.length) main.push(suffix);
  const literal = list => list.map(s => '    ' + s.replace(/\r\n?|\n/g, '\n    ')).join('\n') + '\n';
  return { main: main.join('\n'), extra: extra.join('\n'),
    markdown: '# Handoff\n\n' + literal(main) + (extra.length ? '\n## Appendix\n\n' + literal(extra) : '') };
}

const handoff = checked({
  name: 'handoff_pack',
  description: 'Build a reviewable handoff from one selected transcript. Keep active user requests and constraints with turn references. 生成可复核的交接稿，隐藏已撤回和标记私密的内容。',
  inputSchema: object({
    transcript: str(65536, 'Role-labelled text or one JSON transcript encoded as text. 用 用户：、助手：标注发言，每条私密消息开头写【私密】或 [private]。'),
    head: str(5, 'Optional endpoint by import order, e.g. n4. 有多个分支时指定结束节点。'),
    lang
  }, ['transcript']),
  example: { transcript: '用户：把标题改为蓝色。\n用户：撤回标题颜色。\n用户：【私密】练习用的草稿。\n助手：建议调整正文。\n用户：只改标题字号到 22 磅。不要改正文。' }
}, ({ transcript, head, lang }) => {
  const en = lang === 'en';
  let doc, rows;
  try { doc = parseTranscript(transcript); }
  catch { fail('Check transcript roles, text and JSON links. 请核对单段对话及分支结构。'); }
  const branch = head ?? doc.head;
  if (!branch || !doc.nodes.some(n => n.id === branch))
    fail('Select an endpoint with head, e.g. n3. 请指定有效结束节点。');
  try {
    doc.nodes.forEach(normalizeWithdrawal);
    rows = Relay.extract(doc, branch);
  } catch { fail('Cannot extract this branch. 请缩短对话并检查分支。'); }
  if (!rows.length || rows.length > 1200)
    fail('Use 1–1200 clauses per handoff. 请按任务拆分交接内容。');
  const safe = rows.map(row => safeDecision(row, en));
  const brief = en ? englishBrief(safe) : Relay.compose(safe);
  const result = Relay.pack(safe, { head: branch, ...brief });
  if (en) {
    const review = safe.find(r => r.state === 'pending' || r.state === 'verify');
    result.next_check = review ? 'Review ' + Relay.idRef(review) + ' locally before acting.'
      : 'Check the next step against the constraints before acting.';
  }
  result.markdown = brief.markdown ?? Relay.markdown(brief.main, brief.extra);
  result.mainChars = Relay.chars(brief.main);
  result.counts = {};
  for (const r of safe) result.counts[r.state] = (result.counts[r.state] ?? 0) + 1;
  return result;
});

const eventSchema = object({
  id: str(84, 'Unique stable id using letters A–Z, digits, dot, underscore or dash.'),
  key: str(60, 'Preference key. 同一偏好请用同一个名称。'),
  value: str(600, 'Preference value. Use private for local-only material.'),
  issued: date, recorded: date, from: date, until: date, revoked: date, approved: date,
  project: str(60, 'Project name, or * for a global default.'),
  once: str(60, 'Restrict to this task id. 仅限此任务。'),
  supersedes: str(84, 'Id permanently replaced in the same scope.'),
  source: choices(['explicit', 'inferred', 'suggestion', 'handoff', 'portable'], 'Only explicit is approved by default.'),
  confirmed: { type: 'boolean' }, private: { type: 'boolean' }, ref: str(120, 'Local provenance, omitted from results.')
}, ['id', 'key', 'value', 'issued']);

const memory = checked({
  name: 'memory_check',
  description: 'Resolve supplied preferences at a project, task and time. Report conflicts, withdrawals and expiry without storing a ledger. 按项目、任务和时间核对偏好，仅输出可用值。',
  inputSchema: object({
    events: { type: 'array', items: eventSchema, maxItems: 250 },
    handoff: str(1000000, 'Optional handoff_pack result as a JSON string, or its zh markdown. Import into the originating query.task for review only. 交接稿仅作为草稿。'),
    query: object({ project: str(60, 'A specific project. 不能填 *。'), at: date, known: date,
      task: str(60, 'Task id. Omitting it excludes one-off instructions.') }, ['project', 'at']),
    lang
  }, ['query']),
  example: {
    events: [
      { id: 'base', key: '语言', value: '中文', issued: '2026-01-01T00:00Z' },
      { id: 'temp', key: '语言', value: '英文', project: '指南', issued: '2026-01-02T00:00Z', once: '封面' },
      { id: 'old', key: '格式', value: 'PDF', issued: '2026-01-01T00:00Z', until: '2026-01-03T00:00Z' }
    ],
    query: { project: '指南', task: '正文', at: '2026-01-03T00:00Z' }
  }
}, ({ events = [], query, handoff, lang }) => {
  if (!events.length && !handoff)
    fail('Supply events or a handoff. 请提供偏好事件或交接稿。');
  if (handoff && !query.task)
    fail('Set query.task to the originating task. 导入时请指定原任务。');
  let result, q, imported = 0;
  try {
    q = { ...query, project: Ledger.clean(query.project, 60) };
    if (query.task !== undefined) q.task = Ledger.clean(query.task, 60);
    let input = events;
    if (handoff) {
      const { origin, drafts } = Portable.parse(handoff, q);
      if (!['decisions.json', 'handoff.md'].includes(origin)) throw Error('schema');
      input = Portable.combine(events, drafts);
      imported = input.length - events.length;
    }
    result = Ledger.decide(input, q);
  } catch (e) {
    const msg = {
      date: 'Use ISO timestamps with offsets. 请检查日期和时区。',
      duplicate: 'Duplicate event id. 事件编号不可重复。',
      interval: 'until must be later than from. 截止时间须晚于生效时间。',
      approval: 'Review approval and revocation times. 请核对确认及撤回时间。',
      none: 'No importable actions or constraints. 没有可导入的操作或限制。',
      json: 'Use handoff_pack JSON or Chinese Markdown. 请核对交接稿格式。',
      schema: 'Use handoff_pack JSON or Chinese Markdown. 请核对交接稿格式。',
      limit: 'Use at most 250 events including drafts. 含新草稿最多 250 项。',
      link: 'Check supersedes, issue order and scope. 被替代项须更早且同名同范围。'
    };
    fail(Object.hasOwn(msg, e.message) ? msg[e.message] : 'Check event ids, text and project scope. 请检查偏好字段及项目范围。');
  }
  const indices = new Map(result.rows.map((r, i) => [r.id, i + 1]));
  // Apply privacy after resolution. Hiding a winning value must never allow
  // an obsolete lower-priority value to become current.
  const ids = [], active = [], states = [];
  const privateProject = blocked(q.project);
  for (const [i, r] of result.rows.entries()) {
    let state = result.states.get(r.id);
    if (state === 'active') {
      if (events[i]?.private || privateProject || [r.key, r.value, r.project].some(blocked)) state = 'withheld';
      else {
        ids.push(r.id);
        active.push({ index: i + 1, key: r.key, value: r.value, until: r.until,
          scope: r.once ? 'task' : r.project === '*' ? 'global' : 'project' });
      }
    }
    states.push({ index: i + 1, state });
  }
  const conflicts = result.conflicts.map(group => group.map(r => indices.get(r.id)));
  return {
    at: result.at, known: result.known, active, states, conflicts, imported,
    reviewNeeded: states.some(row => ['draft', 'conflict', 'withheld'].includes(row.state)),
    markdown: ids.length ? Portable.exportText(result, ids, 'md', q, lang === 'en') : ''
  };
});

const MiB = 1024 * 1024;
const sampleDir = path.join(__dirname, '..', 'examples', 'work');
const samples = Object.freeze({
  original: 'original.xlsx', correct: 'correct.xlsx', wrong: 'wrong.xlsx',
  frozen: 'frozen.xlsx', misplaced: 'misplaced.xlsx'
});
const defaultRule = { address: '城市标准!C6', before: 450, after: 500 };
const fileLimit = 8 * MiB;

// The bridge alone authorizes user files. Never forward request paths to a
// subprocess, even when they have already passed the root check.
async function workbooks(args, ctx) {
  let files;
  if (args.demo) {
    if (args.originalFile || args.editedFile)
      fail('Use demo or a pair of files. 样表和自选文件不能混用。');
    files = await Promise.all([samples.original, samples[args.demo]].map(name =>
      fs.readFile(path.join(sampleDir, name)).catch(() => fail('Missing demo workbook. 样表缺失。'))));
  } else {
    const names = [args.originalFile, args.editedFile];
    if (!args.rule || names.some(s => !s || !/\.xlsx$/i.test(s) ||
        /[\x00-\x1f:\\]|^\/|(?:^|\/)\.\.?(?:\/|$)/.test(s)))
      fail('Supply two relative .xlsx names and a rule. 请提供两个工作簿相对文件名及修改规则。');
    try {
      files = await Promise.all(names.map(name => ctx.readFile(name, fileLimit)));
    } catch {
      fail('Check --root and workbook access (8 MiB each). 请检查授权目录与样表大小。');
    }
  }
  if (files.some(b => !Buffer.isBuffer(b) || b.length > fileLimit || b.length < 4 ||
      b.readUInt32LE(0) !== 0x04034b50))
    fail('Expected two ordinary XLSX files up to 8 MiB each. 请提供有效的 XLSX 文件。');
  return files;
}

// Only the two fixed executables below are used. Neither workbook bytes nor
// user-provided values appear in process arguments, environment or logs.
function runChild(executable, argv, input, maxOutput, failure) {
  return new Promise((resolve, reject) => {
    const child = spawn(executable, argv, {
      cwd: sampleDir, shell: false, windowsHide: true, stdio: ['pipe', 'pipe', 'ignore'],
      env: { PATH: process.env.PATH ?? '/usr/local/bin:/usr/bin:/bin' },
      timeout: 10000, killSignal: 'SIGKILL'
    });
    const chunks = [];
    let size = 0;
    const error = msg => reject(new InputError(msg));
    child.on('error', e => error(e.code === 'ENOENT' && executable === 'python3'
      ? 'Python 3 is required for XLSX checks. 请安装 Python 3。' : failure));
    child.stdin.on('error', () => error(failure));
    child.stdout.on('error', () => error(failure));
    child.stdout.on('data', part => {
      size += part.length;
      if (size > maxOutput) {
        child.kill('SIGKILL');
        error('Workbook report exceeds local limits. 请先缩小表格。');
      } else chunks.push(part);
    });
    child.on('close', (code, signal) => {
      if (signal) error('Workbook check stopped at its resource limit. 请先缩小表格。');
      else if (code !== 0 || !size) error(failure);
      else resolve(Buffer.concat(chunks));
    });
    child.stdin.end(input);
  });
}

async function compareWorkbooks(original, edited, rule, amounts) {
  const header = Buffer.alloc(4);
  header.writeUInt32BE(original.length);
  const models = await runChild('python3',
    ['-I', '-S', '-B', path.join(sampleDir, 'xlsx_reader.py'), engine.file('A04', 'audit.py')],
    Buffer.concat([header, original, edited]), 24 * MiB,
    'Check Python 3 and use small, valid XLSX archives. 请检查 Python 3 和工作簿格式。');
  const options = JSON.stringify({ rule: [rule.address, rule.before, rule.after], options: { amounts } });
  const report = await runChild(process.execPath, ['--max-old-space-size=256', engine.file('A04', 'run.cjs')],
    Buffer.concat([Buffer.from(options.slice(0, -1) + ',"files":'), models, Buffer.from('}')]), 8 * MiB,
    'Check original value, sheet, file order and workbook restrictions. 请核对原值、工作表、文件顺序及保护设置。');
  try { return JSON.parse(report).data; }
  catch { fail('Invalid workbook report. 无法读取核对结果。'); }
}

const verdicts = {
  pass: ['本次核对通过。', 'Passed the supported checks.'],
  fail: ['发现需要修复的改动。', 'Unexpected edits or calculation results found.'],
  unknown: ['部分检查未能确认。', 'Some checks could not be completed.']
};
const numberOrNull = n => Number.isFinite(n) ? n : null;
function cellLabel(address) {
  const match = /^(.*?)(![A-Z]{1,3}\d{1,7})?$/.exec(address);
  if (!match || match[1].length > 31 || blocked(match[1]) || /[\x00-\x1f]/.test(match[1]))
    return '[sheet]' + (match?.[2] ?? '');
  return address;
}
function item({ address, kind, message, axis, start, end, hidden }) {
  const row = { kind, address: cellLabel(address) };
  if (kind === 'visibility' && (axis === 'row' || axis === 'column'))
    Object.assign(row, { axis, start, end, hidden });
  if (kind === 'formula') row.change = message.startsWith('公式被替换为固定值') ? 'frozen'
    : message.startsWith('公式被替换为空白') ? 'removed'
    : message.startsWith('新增') ? 'added' : 'modified';
  return row;
}

// Never return A04's full workbook report, raw cell strings or formulas.
function workbookSummary(d, en) {
  const maxItems = 80;
  const unknownCells = d.unknown.filter(s => /![A-Z]{1,3}\d{1,7}$/.test(s));
  const unknownReasons = [...new Set(d.unknown.map(s =>
    s.includes('不符合差旅模板') ? 'unsupported_layout' :
    s.includes('手动计算') ? 'manual_calculation' :
    s.includes('没有空位') ? 'no_probe_row' :
    /![A-Z]{1,3}\d{1,7}$/.test(s) ? 'unresolved_cell' : 'review_workbook'))];
  return {
    outcome: d.outcome, summary: verdicts[d.outcome][en ? 1 : 0],
    target_ok: d.target_ok, rule: { ...d.rule, address: cellLabel(d.rule.address) },
    observed: numberOrNull(d.observed), totals: d.totals.map(numberOrNull),
    computed: d.computed, formula_count: d.formula_count,
    probes: d.probes.map(p => ({ address: cellLabel(p.address), amount: p.amount, ok: p.ok,
      expected: p.expected, actual: numberOrNull(p.actual), original: numberOrNull(p.original),
      total: numberOrNull(p.total) })),
    issueCount: d.issues.length, issues: d.issues.slice(0, maxItems).map(item),
    noteCount: d.notes.length, notes: d.notes.slice(0, maxItems).map(item),
    updateCount: d.updates.length, updates: d.updates.slice(0, maxItems).map(row => cellLabel(row.address)),
    unknownCount: d.unknown.length, unknownReasons, unknownCells: unknownCells.slice(0, maxItems).map(cellLabel),
    probeStatus: d.probes.length === 0 ? 'unavailable'
      : d.probes.some(p => p.ok === false) ? 'fail' : d.probes.some(p => p.ok === null) ? 'unknown' : 'pass',
    truncated: [d.issues, d.notes, d.updates, unknownCells].some(list => list.length > maxItems)
  };
}

const workbook = checked({
  name: 'verify_xlsx_edit',
  description: 'Verify a single numeric Excel edit, formula integrity and supported recalculations. Use demo or two .xlsx files under --root with a rule. 只读核对单格改动、公式冻结和错位。',
  inputSchema: object({
    demo: choices(Object.keys(samples), 'Bundled test pair. 样表默认检查城市标准!C6 从 450 改为 500。'),
    originalFile: str(400, 'Original .xlsx relative to --root. 请使用相对路径。'),
    editedFile: str(400, 'Edited .xlsx relative to --root. 请使用相对路径。'),
    rule: object({
      address: str(45, 'Sheet!C6, e.g. 城市标准!C6. Use the worksheet name without quotes.'),
      before: { type: 'number' }, after: { type: 'number' }
    }, ['address', 'before', 'after']),
    amounts: { type: 'array', items: { type: 'number', minimum: 0 }, minItems: 1, maxItems: 8,
      description: 'Expense probes for the travel template only. 默认独立试算 480 和 520。' },
    lang
  }),
  example: { demo: 'frozen' }
}, async (args, ctx) => {
  const rule = args.rule ?? defaultRule;
  const address = /^([^!\x00-\x1f]{1,31})!\$?([a-zA-Z]{1,3})\$?([1-9]\d{0,6})$/.exec(rule.address);
  if (!address || Number(address[3]) > 1048576 ||
      [...address[2].toUpperCase()].reduce((n, c) => n * 26 + c.charCodeAt(0) - 64, 0) > 16384 ||
      rule.before === rule.after)
    fail('Use Sheet!C6 and two different numbers. 请核对单元格坐标和改前、改后值。');
  const [original, edited] = await workbooks(args, ctx);
  const normalized = { ...rule, address: address[1] + '!' + address[2].toUpperCase() + address[3] };
  const data = await compareWorkbooks(original, edited, normalized, args.amounts);
  return workbookSummary(data, args.lang === 'en');
});

module.exports = [handoff, memory, workbook];
