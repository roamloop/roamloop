'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const tools = require('../tools/work.cjs');
const { handoff_pack: pack, memory_check: check } = Object.fromEntries(tools.map(t => [t.name, t.invoke]));
const day = n => '2026-01-0' + n + 'T00:00Z';
const query = { at: day(8), project: 'Poster', task: 'Cover' };
const event = (id, value, issued, options) => ({ id, key: 'Format', value, issued: day(issued), ...options });
const base = event('a', 'PDF', 1);
const hidden = event('b', 'SVG', 2, { private: true });
const copy = event('c', 'SVG', 2);

test('English region guard blocks the conflicting next step and both output copies', () => {
  const out = pack({ lang: 'en', transcript:
    'User: Do not change the footer.\nUser: Please change the footer color to Indigo.' });
  assert.deepEqual(out.decisions.map(r => r.state), ['guard', 'pending']);
  assert.equal(out.decisions[1].related, 'n1.1');
  assert.match(out.markdown, /Constraint .*footer/);
  assert.doesNotMatch(JSON.stringify(out), /Indigo|Next  /);
});

test('English title and footer edits stay independent before and after named withdrawal', () => {
  const transcript = 'User: Please change the title color to Sky Blue.\nUser: Please change the footer color to Indigo.';
  assert.equal(pack({ transcript, lang: 'en' }).counts.active, 2);
  const out = pack({ transcript: transcript + '\nUser: Withdraw the title color change.', lang: 'en' });
  assert.deepEqual(out.decisions.map(r => r.state), ['superseded', 'active', 'revoked']);
  assert.match(out.main, /Next .*Indigo/);
  assert.doesNotMatch(JSON.stringify(out), /Sky Blue/);
});

test('A private member of the winning tie suppresses all copies in any order, including after handoff import', () => {
  for (const pair of [[copy, hidden], [hidden, copy]]) {
    for (const handoff of ['', '# 交接稿\n\n    下一步　请保留封面 #01\n']) {
      const result = check({ query, events: [base, ...pair], ...(handoff && { handoff }) });
      assert.deepEqual(result.active, []);
      assert.equal(result.markdown, '');
      assert.equal(result.reviewNeeded, true);
      assert.deepEqual(result.states.slice(0, 3).map(r => r.state), ['shadow', 'withheld', 'withheld']);
      assert.doesNotMatch(JSON.stringify(result), /Format|SVG|PDF|封面/);
    }
  }
});

test('Normalization and timezone equality do not leak a tied key, value or reference into a mixed report', () => {
  const pub = { ...copy, key: 'LayoutMarker', value: 'Moonstone', ref: 'VisibleMarker' };
  const local = { ...hidden, key: 'ＬＡＹＯＵＴＭＡＲＫＥＲ', value: 'Moonstone', ref: 'LocalMarker',
    issued: '2026-01-02T08:00+08:00' };
  const result = check({ query, events: [base, pub, local] });
  assert.deepEqual(result.active.map(r => r.value), ['PDF']);
  assert.match(result.markdown, /Format: PDF/);
  assert.doesNotMatch(JSON.stringify(result), /LayoutMarker|ＬＡＹＯＵＴＭＡＲＫＥＲ|Moonstone|LocalMarker|VisibleMarker/);
  for (const optional of [{ once: 'next' }, { project: 'Guide' }, { until: query.at }, { confirmed: false }])
    assert.deepEqual(check({ query, events: [copy, { ...hidden, ...optional }] }).active.map(r => r.value), ['SVG']);
});

test('Never-effective replacements do not erase a working rule, subsequent expiry or withdrawal keeps it retired', () => {
  const next = { ...copy, supersedes: 'a', from: day(4) };
  for (const changed of [{ revoked: day(3) }, { revoked: day(4) },
    { source: 'suggestion', confirmed: true, approved: day(6), until: day(5) }]) {
    const result = check({ query, events: [base, { ...next, ...changed }] });
    assert.deepEqual(result.active.map(r => r.value), ['PDF']);
    assert.doesNotMatch(JSON.stringify(result), /SVG/);
  }
  for (const changed of [{ until: day(5) }, { revoked: day(5) }]) {
    const result = check({ query, events: [base, { ...next, ...changed }] });
    assert.deepEqual(result.active, []);
    assert.equal(result.states[0].state, 'replaced');
    assert.doesNotMatch(JSON.stringify(result), /SVG|PDF|Format/);
  }
});
