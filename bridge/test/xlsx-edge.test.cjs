'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const verify = require('../tools/work.cjs').find(t => t.name === 'verify_xlsx_edit').invoke;
const dir = path.join(__dirname, '..', 'examples', 'work');
const args = require(path.join(dir, 'xlsx.json'));

// Fault injection only on bundled samples. Keep both archives in memory.
function sample(name, sheet, edits) {
  return execFileSync('python3', ['-I', '-S', '-B', '-c', `
import io, json, sys, zipfile
name, sheet, edits = json.load(sys.stdin.buffer)
data = io.BytesIO()
with zipfile.ZipFile(name + ".xlsx") as src, zipfile.ZipFile(data, "w") as copy:
    for entry in src.infolist():
        raw = src.read(entry)
        if entry.filename == f"xl/worksheets/sheet{sheet}.xml":
            for old, new in edits:
                assert old.encode() in raw
                raw = raw.replace(old.encode(), new.encode(), 1)
        copy.writestr(entry, raw)
sys.stdout.buffer.write(data.getvalue())
`], { cwd: dir, input: JSON.stringify([name, sheet, edits]) });
}
const compare = (original, edited, lang = 'zh') => verify({ ...args, lang }, {
  readFile: async name => name === args.originalFile ? original : edited
});

test('hidden rows and columns identify the changed range without cell contents', async () => {
  const old = sample('original', 3, []);
  const column = 'min="5" max="5" width="19" hidden="0"';
  for (const [axis, start, address, edit] of [
    ['row', 6, '报销!B6', ['<x:row r="6"', '<x:row r="6" hidden="1"']],
    ['column', 5, '报销!E5', [column, column.replace('hidden="0"', 'hidden="true"')]]
  ]) {
    const edited = sample('correct', 3, [edit]);
    const result = await compare(old, edited);
    assert.equal(result.target_ok, true);
    assert.equal(result.outcome, 'fail');
    assert.deepEqual(result.issues, [{ kind: 'visibility', address, axis, start, end: start, hidden: true }]);
    assert.equal((await compare(sample('original', 3, [edit]), edited)).outcome, 'pass');
  }
});

test('an existing service fee puts the travel total outside scope, while stale caches still fail', async () => {
  const fee = (name, total, cache) => sample(name, 1, [
    ['合计', '合计（含固定服务费 30 元）'], ['SUM(C6:C8)', 'SUM(C6:C8)+30'],
    ['<x:v>' + total + '</x:v>', '<x:v>' + cache + '</x:v>']
  ]);
  const original = fee('original', 1230, 1260);
  const result = await compare(original, fee('correct', 1260, 1290), 'en');
  assert.equal(result.outcome, 'unknown');
  assert.equal(result.target_ok, true);
  assert.deepEqual(result.totals, [1260, 1290]);
  assert.deepEqual(result.issues, []);
  assert.deepEqual(result.unknownReasons, ['unsupported_layout']);
  assert.equal(result.probeStatus, 'unavailable');
  assert.doesNotMatch(JSON.stringify(result), /合计|服务费|SUM\(/);
  const stale = await compare(original, fee('correct', 1260, 1260));
  assert.equal(stale.outcome, 'fail');
  assert.deepEqual(stale.issues, [{ kind: 'cache', address: '汇总!C9' }]);
});
