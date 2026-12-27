'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const engine = require('../src/engine.cjs');
const { context } = require('../src/context.cjs');
const Relay = engine('A03', 'core.js');
const tools = require('../tools/work.cjs');
const { handoff_pack: pack, memory_check: check, verify_xlsx_edit: verify } =
  Object.fromEntries(tools.map(t => [t.name, t.invoke]));
const examples = path.join(__dirname, '..', 'examples', 'work');
const sample = file => require(path.join(examples, file + '.json'));
const data = file => fs.readFile(path.join(examples, file));
const query = { at: '2026-01-05T00:00Z', project: 'Guide', task: 'layout' };
const event = (id, value, options = {}) => ({
  id, key: 'Format', value, issued: '2026-01-01T00:00Z', ...options
});
const states = result => result.states.map(row => row.state);
const onlySafe = error => error.name === 'InputError' && !/hiddenMarker|\/Users\/|\.xlsx:\d/i.test(error.message);
const json = obj => JSON.stringify(obj);

test('tools have closed schemas and runnable JSON examples', async () => {
  assert.equal(tools.length, 3);
  for (const tool of tools) {
    assert.equal(tool.inputSchema.type, 'object');
    assert.equal(tool.inputSchema.additionalProperties, false);
    const args = structuredClone(tool.example);
    const result = await tool.invoke(args);
    assert.deepEqual(JSON.parse(json(result)), result);
    assert.deepEqual(args, tool.example);
    for (const invalid of [null, [], 'hiddenMarker', { ...args, hiddenMarker: 1 },
      JSON.parse('{"__proto__":{"hiddenMarker":true}}')])
      assert.throws(() => tool.invoke(invalid), onlySafe);
  }
});

test('handoff keeps source ids, constraints and actionable text, strips inactive wording everywhere', () => {
  const out = pack(sample('handoff.zh'));
  assert.match(out.markdown, /只改标题字号到 22 磅 #05/);
  assert.match(out.main, /限制.*不要改正文/);
  assert.doesNotMatch(json(out), /蓝色|换掉|本地备注/);
  assert.equal(out.decisions[0].by, 'n2.1');
  assert.deepEqual(out.decisions.map(r => r.state),
    ['superseded', 'revoked', 'proposal', 'pending', 'active', 'guard']);
  assert.equal(Relay.unpack(JSON.parse(json(out))).main, out.main);
  assert.deepEqual(out.sources, []);
});

test('English retractions, local-only text, assistant echoes and pending conflicts stay out', () => {
  const out = pack(sample('handoff.en'));
  assert.match(out.markdown, /^# Handoff/);
  assert.match(out.main, /Next .*22 pt/);
  assert.match(out.main, /Constraint .*footer/);
  assert.doesNotMatch(json(out), /blue|Draft notes|illustration/);
  for (const transcript of [
    'User: Please change the title color to hiddenMarker.\nUser: Please withdraw the color change.',
    'User: Please set the title to hiddenMarker.\nUser: Do not share the previous message.',
    'User: [private] Please set the title to hiddenMarker.\nAssistant: Done, hiddenMarker.',
    'User: Please keep password = hiddenMarker.',
    '助手：建议把内部代号改成 hiddenMarker。\n用户：采纳。',
    '用户：请把标题改成 hiddenMarker。\n助手：已把标题改成 hiddenMarker。\n用户：撤回标题。',
    '用户：不要改正文。\n用户：改正文为 hiddenMarker。'
  ]) {
    const r = pack({ transcript });
    assert.doesNotMatch(json(r), /hiddenMarker/, transcript);
    assert.equal(r.counts.active ?? 0, 0);
  }
});

test('JSON privacy flags on messages and tree nodes survive transcript parsing', () => {
  const turn = { role: 'user', content: 'Please set the title to hiddenMarker.' };
  const next = { role: 'user', content: 'Please set the font size to 24 pt.' };
  for (const doc of [
    [{ ...turn, private: true }, next],
    { messages: [{ ...turn, private: true }, next] },
    { mapping: { a: { private: true, message: turn }, b: { parent: 'a', message: next } } },
    { nodes: [{ id: 'a', message: { ...turn, private: true } }, { id: 'b', parent: 'a', message: next }] }
  ]) {
    const out = pack({ transcript: json(doc) });
    assert.doesNotMatch(json(out), /hiddenMarker/);
    assert.match(out.markdown, /24 pt/);
  }
});

test('handoff branch selection is explicit and isolated', () => {
  const transcript = json({ nodes: [
    { id: 'base', role: 'user', content: '请把标题改成绿色。' },
    { id: 'keep', parent: 'base', role: 'user', content: '请改行距。' },
    { id: 'undo', parent: 'base', role: 'user', content: '撤回上一条。请改字号。' }
  ] });
  assert.throws(() => pack({ transcript }), /head/);
  assert.throws(() => pack({ transcript, head: 'n99' }), /head/);
  const out = pack({ transcript, head: 'n3' });
  assert.equal(out.branch, 'n3');
  assert.match(out.main, /改字号/);
  assert.doesNotMatch(json(out), /绿色|行距/);
  assert.match(pack({ transcript, head: 'n2' }).main, /绿色/);
  assert.throws(() => pack({ transcript: '{"hiddenMarker":' }), onlySafe);
});

test('both briefs cap the body at 600 code points without splitting long instructions', () => {
  const long = '🧩'.repeat(680);
  for (const lang of ['zh', 'en']) {
    const out = pack({ transcript: '用户：请核对' + long + '。\n用户：不要改正文。', lang });
    assert.equal(Array.from(out.main).length, out.mainChars);
    assert.ok(out.mainChars <= 600);
    assert.ok(out.extra.includes(long));
    assert.ok(out.markdown.includes(long));
    assert.ok(out.main.includes('不要改正文'));
    assert.doesNotMatch(out.main, /🧩/);
  }
});

test('handoff JSON and Chinese Markdown imports remain unconfirmed, never override an active rule', () => {
  const zh = pack(sample('handoff.zh'));
  const en = pack(sample('handoff.en'));
  for (const handoff of [json(zh), zh.markdown, json(en)]) {
    const r = check({ query, events: [event('base', 'PNG')], handoff });
    assert.equal(r.imported, 2);
    assert.deepEqual(states(r), ['active', 'draft', 'draft']);
    assert.deepEqual(r.active.map(a => a.value), ['PNG']);
    assert.doesNotMatch(json(r), /字号|22 pt|footer/);
    assert.equal(r.reviewNeeded, true);
  }
  assert.throws(() => check({ query: { at: query.at, project: query.project }, handoff: json(en) }), onlySafe);
  assert.throws(() => check({ query, handoff: 'hiddenMarker' }), onlySafe);
});

test('memory priority, conflict, project and task expiry', () => {
  const input = sample('memory.zh');
  const r = check(input);
  assert.deepEqual(states(r), ['shadow', 'shadow', 'active', 'conflict', 'conflict']);
  assert.deepEqual(r.conflicts, [[4, 5]]);
  assert.deepEqual(r.active.map(x => x.value), ['中英双语']);
  assert.match(r.markdown, /仅限本次任务/);
  assert.doesNotMatch(json(r), /PDF|DOCX/);
  for (const task of ['正文', undefined]) {
    const q = { ...input.query };
    if (task) q.task = task;
    else delete q.task;
    const next = check({ ...input, query: q });
    assert.equal(next.active[0].value, '英文');
    assert.equal(next.states[2].state, 'spent');
    assert.doesNotMatch(json(next), /中英双语/);
  }
  const elsewhere = check({ ...input, query });
  assert.equal(elsewhere.active[0].value, '中文');
  assert.equal(elsewhere.states[1].state, 'elsewhere');
});

test('memory excludes expired rules at the offset boundary, suggestions, withdrawn and private content', () => {
  const r = check(sample('memory.en'));
  assert.equal(r.at, '2026-01-05T08:00:00.000Z');
  assert.deepEqual(states(r), ['active', 'spent', 'expired', 'revoked', 'draft', 'withheld']);
  assert.match(r.markdown, /Output: PDF/);
  assert.doesNotMatch(json(r), /SVG|PNG|blue|Pages|Paper draft|internal/);
  const input = [event('base', 'stale'), event('override', 'hiddenMarker', { private: true, project: query.project })];
  const hidden = check({ events: input, query });
  assert.deepEqual(states(hidden), ['shadow', 'withheld']);
  assert.equal(hidden.markdown, '');
  assert.doesNotMatch(json(hidden), /hiddenMarker|stale/);
  const risky = check({ events: [event('a', 'password = hiddenMarker')], query });
  assert.deepEqual(states(risky), ['withheld']);
  assert.doesNotMatch(json(risky), /hiddenMarker/);
});

test('approved replacement stays retired after revocation, earlier knowledge sees predecessor', () => {
  const events = [
    event('a', 'TXT'),
    event('b', 'SVG', { issued: '2026-01-02T00:00Z', recorded: '2026-01-03T00:00Z',
      supersedes: 'a', revoked: query.at })
  ];
  const now = check({ events, query });
  assert.deepEqual(states(now), ['replaced', 'revoked']);
  assert.deepEqual(now.active, []);
  assert.doesNotMatch(json(now), /TXT|SVG/);
  const early = check({ events, query: { ...query, known: '2026-01-02T12:00Z' } });
  assert.deepEqual(states(early), ['active', 'unknown']);
  assert.equal(early.active[0].value, 'TXT');
  assert.doesNotMatch(json(early), /SVG/);
});

test('invalid or ambiguous fields fail without quoting raw input', () => {
  const row = event('x', 'hiddenMarker');
  for (const events of [[], [row, row], [{ ...row, confirmed: 'true' }], [{ ...row, private: 1 }],
    [{ ...row, issued: '2026-02-30T00:00Z' }], [{ ...row, supersedes: 'hiddenMarker' }],
    [{ ...row, until: row.issued }], [{ ...row, revoked: '2025-12-01T00:00Z' }]])
    assert.throws(() => check({ events, query }), onlySafe);
  assert.throws(() => check({ events: [row], query: { ...query, at: 'hiddenMarker' } }), onlySafe);
});

test('five real workbooks exercise target, wrong amount, frozen formula and adjacent-cell edits', async () => {
  const files = new Map();
  const root = await context(examples);
  const readFile = async (name, limit) => {
    assert.equal(limit, 8 * 1024 * 1024);
    const bytes = await root.readFile(name, limit);
    files.set(name, bytes);
    return bytes;
  };
  const results = {};
  for (const name of ['original', 'correct', 'wrong', 'frozen', 'misplaced']) {
    const editedFile = name + '.xlsx';
    const args = { ...sample('xlsx'), editedFile };
    const r = results[name] = await verify(args, { readFile });
    assert.equal(r.outcome, name === 'correct' ? 'pass' : 'fail');
    assert.deepEqual(r.totals, [1230, name === 'original' ? 1230 : 1260]);
    assert.equal(r.target_ok, name === 'correct' || name === 'frozen');
    assert.equal(r.truncated, false);
    assert.doesNotMatch(json(r), /\.xlsx|MIN\(|VLOOKUP\(/);
  }
  assert.equal(results.original.observed, 450);
  assert.equal(results.wrong.observed, 490);
  assert.equal(results.correct.computed, results.correct.formula_count);
  assert.equal(results.correct.issueCount, 0);
  assert.deepEqual(results.correct.probes.map(p => p.actual), [0, 480, 500, 500]);
  assert.equal(results.frozen.probeStatus, 'fail');
  assert.deepEqual(results.frozen.probes.map(p => p.expected), [0, 480, 500, 500]);
  assert.deepEqual(results.frozen.probes.map(p => p.actual), [480, 480, 480, 480]);
  assert.ok(results.frozen.issues.some(i => i.kind === 'formula' && i.address === '报销!E6' && i.change === 'frozen'));
  assert.ok(results.frozen.issues.some(i => i.kind === 'probe' && i.address === '报销!E9'));
  assert.ok(results.misplaced.issues.some(i => i.kind === 'value' && i.address === '城市标准!C7'));
  for (const [name, bytes] of files) assert.deepEqual(await data(name), bytes);
});

test('changing the authorized coordinate changes the verdict on the same XLSX bytes', async () => {
  const original = await verify({ demo: 'misplaced' });
  assert.equal(original.outcome, 'fail');
  const allowed = await verify({
    demo: 'misplaced', lang: 'en',
    rule: { address: '城市标准!$c$7', before: 400, after: 500 }, amounts: [423, 510]
  });
  assert.equal(allowed.outcome, 'pass');
  assert.deepEqual(allowed.probes.map(p => p.actual), [423, 500]);
  assert.match(allowed.summary, /Passed/);
});

test('ordinary English workbook recalculates dependencies but cannot verify travel probes', async () => {
  const out = await verify(sample('xlsx.en'), await context(examples));
  assert.equal(out.outcome, 'unknown');
  assert.equal(out.target_ok, true);
  assert.equal(out.computed, 1);
  assert.equal(out.observed, 12);
  assert.deepEqual(out.updates, ['Rates!C2']);
  assert.equal(out.issueCount, 0);
  assert.equal(out.probeStatus, 'unavailable');
  assert.deepEqual(out.unknownReasons, ['unsupported_layout']);
  assert.deepEqual(out.probes, []);
});

test('file reads require the bridge capability and reject traversal, invalid ZIPs and oversized data', async () => {
  const args = sample('xlsx');
  await assert.rejects(verify(args), onlySafe);
  await assert.rejects(verify(args, await context()), onlySafe);
  await assert.rejects(verify(args, { readFile: async () => { throw Error('/Users/hiddenMarker'); } }), onlySafe);
  for (const bytes of [Buffer.from('hiddenMarker'), Buffer.from('PK\x03\x04hiddenMarker'), Buffer.alloc(8388609)])
    await assert.rejects(verify(args, { readFile: async () => bytes }), onlySafe);
  let reads = 0;
  for (const originalFile of ['../hiddenMarker.xlsx', 'sub/../hiddenMarker.xlsx',
    '/hiddenMarker.xlsx', 'C:\\hiddenMarker.xlsx', 'file:///hiddenMarker.xlsx', 'hiddenMarker.xlsm'])
    await assert.rejects(verify({ ...args, originalFile }, { readFile: async () => { reads++; } }), onlySafe);
  assert.equal(reads, 0);
});

test('incomplete pairs, malformed rules and reversed originals produce safe errors', async () => {
  const args = sample('xlsx');
  const readSamples = await context(examples);
  for (const input of [{}, { originalFile: args.originalFile }, { ...args, demo: 'wrong' },
    { ...args, originalFile: args.editedFile, editedFile: args.originalFile },
    { ...args, rule: { ...args.rule, address: 'hiddenMarker!A1' } },
    { ...args, rule: { ...args.rule, address: 'hiddenMarker!XFE1' } },
    { ...args, rule: { ...args.rule, before: args.rule.after } }])
    await assert.rejects(verify(input, readSamples), onlySafe);
  for (const input of [{ demo: '../hiddenMarker' }, { demo: 'constructor' }, { ...args, amounts: [] },
    { ...args, amounts: [-1] }, { ...args, amounts: [NaN] }, { ...args, rule: { ...args.rule, after: '500' } }])
    assert.throws(() => verify(input, readSamples), onlySafe);
});
