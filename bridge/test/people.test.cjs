'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const engine = require('../src/engine.cjs');
const A16 = engine('A16','engine.js');
const B05 = engine('B05','core.js');
const A22 = engine('A22','core.js');
const [human, review] = require('../tools/people.cjs');
const task = args => human.invoke(args);
const first = args => review.invoke(args);
const submit = settings => task({op:'submit',...settings});
const call = (r,op,args = {}) => task({op,state:r.state,...args});
const deliver = (r,to,id,slot,choice='B',completed=false) =>
  call(r,'callback',{to,event:{job:r.job,id,slot,choice,completed}});
const clone = data => JSON.parse(JSON.stringify(data));
const sample = () => clone(review.example.batch);
const packet = (sessions,withdrawn=[]) => ({...B05.task,sessions,withdrawn});
const code = n => n.toString(16).padStart(24,'0');
const seal = data => createHash('sha256').update(B05.stable(data)).digest('hex');
const callbackSessions = sessions => sessions.map(row => ({...row,first_obstacle:'unknown'}));

test('human_task uses an explicit, repeatable A16 playback. Repeated status consumes nothing', () => {
  const r = task(human.example);
  assert.deepEqual([r.status,r.accepted,r.duplicates,r.archived,r.missing,r.closed_at,r.max_points],
    ['expired',2,1,1,1,10,24]);
  assert.equal(r.archive[0].kind,'late');
  assert.deepEqual(r.sessions,callbackSessions(A16.replay(A16.parse(r.state)).sessions));
  assert.deepEqual(call(clone(r),'status'),r);
  assert.deepEqual(task(human.example),r);
  assert.equal(r.outbox,'pending');
  const resumed = call(r,'resume');
  assert.deepEqual(resumed.result,{receipt:'export-v1',decision:'compare',choices:{A:1,B:1},missing:1});
  assert.equal(resumed.resumes,1);
  assert.deepEqual(call(clone(resumed),'resume'),resumed);
  assert.equal(r.state.tape.events.length,4);
});

test('out-of-order slots, retries, collisions and competing deliveries keep the first valid answers', () => {
  let r = submit({slots:2});
  assert.equal(r.status,'open');
  assert.equal(r.state.tape.events.length,0);
  assert.throws(() => call(r,'resume'));
  r = deliver(r,1,'d2',2);
  assert.equal(r.callback.kind,'accepted');
  r = deliver(r,1,'d2',2);
  assert.equal(r.callback.kind,'duplicate');
  r = deliver(r,1,'d2',1);
  assert.equal(r.callback.kind,'collision');
  r = deliver(r,1,'d3',2);
  assert.equal(r.callback.kind,'taken');
  r = deliver(r,3,'d1',1,'A',true);
  assert.equal(r.status,'complete');
  assert.throws(() => call(r,'cancel'));
  r = deliver(r,5,'d4',1);
  assert.equal(r.callback.kind,'after_complete');
  assert.deepEqual(r.archive.map(e => e.kind),['collision','taken','after_complete']);
  assert.deepEqual([r.accepted,r.duplicates,r.choices],[2,1,{A:1,B:1}]);
  assert.deepEqual(r.sessions.map(s => s.at_min),[3,1]);
  assert.equal(call(r,'resume').result.decision,'compare');
});

test('deadline wins ties. A silent job resumes once and cancellation never resumes', () => {
  let r = submit({deadline:4,version:3});
  r = deliver(r,4,'d1',1);
  assert.equal(r.callback.kind,'late');
  assert.deepEqual([r.accepted,r.status,r.outbox],[0,'expired','pending']);
  const done = call(r,'resume');
  assert.deepEqual([done.result.receipt,done.result.decision],['export-v3','no_response']);
  assert.deepEqual(call(done,'resume'),done);
  assert.throws(() => first({task:r.state}),/export v1/);
  const partial = deliver(submit(),2,'d2',2);
  const cancelled = call(partial,'cancel');
  assert.deepEqual(call(cancelled,'cancel'),cancelled);
  const late = deliver(cancelled,10,'d1',1);
  assert.deepEqual([late.accepted,late.outbox,late.callback.kind],[1,'none','after_cancelled']);
  assert.throws(() => call(late,'resume'));
});

test('scripted events and injected callbacks keep deterministic virtual arrival order', () => {
  let r = submit({scenario:'split'});
  assert.equal(r.accepted,0);
  r = deliver(r,2,'d8',1);
  assert.equal(r.callback.kind,'taken');
  r = call(r,'status',{to:7});
  assert.deepEqual([r.accepted,r.duplicates,r.archived],[2,1,1]);
  assert.throws(() => call(r,'status',{to:6}));
  r = call(r,'resume',{to:10});
  assert.equal(r.result.decision,'compare');
  const final = call(r,'status',{to:240});
  assert.deepEqual(final.archive.map(e => e.kind),['taken','late']);
  assert.equal(final.resumes,1);
  for (const scenario of ['complete','silent','partial','reordered','split','custom']) {
    for (const slots of [1,3,12]) {
      const start = submit({scenario,slots,deadline:4,seed:7});
      const end = call(start,'status',{to:240});
      const expected = A16.replay(A16.tape({scenario,slots,deadline:4,seed:7},undefined,240));
      expected.sessions = callbackSessions(expected.sessions);
      for (const key of ['accepted','choices','duplicates','archived','sessions','closed_at']) {
        assert.deepEqual(end[key],expected[key],scenario+' / '+key);
      }
    }
  }
});

test('reject cross-job, out-of-range, forged and mixed-operation requests without disclosing their values', () => {
  const r = submit({slots:2});
  const state = clone(r.state);
  const event = {id:'d1',job:r.job,slot:1,choice:'A',completed:true};
  const secret = 'DO_NOT_ECHO';
  for (const bad of [
    {op:'submit',state}, {op:'submit',slots:13}, {op:'status'}, {op:'status',state,to:241},
    {op:'status',state,version:2}, {op:'cancel',state,event}, {op:'submit',requirement:secret},
    ...[{job:'export-v2'},{slot:3},{choice:'C'},{at:1},{id:secret},{completed:0},{[secret]:true}]
      .map(change => ({op:'callback',state,event:{...event,...change}}))
  ]) assert.throws(() => task(bad), e => !e.message.includes(secret));
  state.tape.cursor = 1;
  assert.throws(() => task({op:'status',state}),/snapshot|state/);
  state.tape.config.a = secret;
  state.checksum = seal(state.tape);
  assert.throws(() => task({op:'status',state}),e => !e.message.includes(secret));
  assert.deepEqual(r,submit({slots:2}));
});

test('A16 callbacks are a separate source. Arrival minutes never become click times or demand', () => {
  const taskState = task(human.example).state;
  const r = first({task:taskState});
  assert.deepEqual(r.callbacks.map(row => row.total),[1,1]);
  assert.deepEqual(r.callbacks.map(row => row.median_entry_ms),[null,null]);
  assert.deepEqual(r.callbacks.map(row => row.known),[0,0]);
  assert.equal(r.a22.records,0);
  assert.equal(r.a22.requesters,0);
  const again = first({state:clone(r.state),task:taskState});
  assert.deepEqual(again,r);
  const id = r.state.review.sessions[0].session_id;
  const removed = first({state:r.state,withdraw:[id]});
  assert.deepEqual(removed.a22.packet.withdrawn,[]);
  assert.deepEqual(first({state:removed.state,task:taskState}),removed);
});

test('callbacks with either outcome never establish an obstacle or change prediction scores', () => {
  let t = submit({slots:2});
  t = deliver(t,2,'d71',1,'B',false);
  t = deliver(t,3,'d72',2,'A',true);
  assert.deepEqual(t.sessions.map(s => s.first_obstacle),['unknown','unknown']);
  const r = first({task:t.state,prediction:{A:'entry',B:'none'}});
  assert.deepEqual(r.callbacks.map(row => [row.completed,row.closed]),[[0,1],[1,0]]);
  for (const row of r.callbacks) {
    assert.deepEqual([row.known,row.hits,row.missed_obstacles,row.first_miss],[0,0,0,null]);
    assert.deepEqual([row.stages.unknown,row.visible_traces,row.median_entry_ms],[1,0,null]);
  }
  assert.deepEqual(first({state:r.state,task:t.state}),r);
});

test('legacy callback labels upgrade without losing withdrawals or conflicting with replay', () => {
  const taskState = task(human.example).state;
  const original = first({task:taskState,batch:sample()});
  const current = first({state:original.state,withdraw:[code(2)]});
  const old = clone(current.state);
  const unfinished = old.review.sessions.find(s => s.origin === 'A16' && s.outcome === 'closed');
  unfinished.first_obstacle = 'entry';
  old.checksum = seal(old.review);
  assert.deepEqual(first({state:old}),current);
  assert.deepEqual(first({state:old,task:taskState,batch:sample()}),current);
  assert.deepEqual(current.a22.packet.withdrawn,[code(2)]);
  assert.equal(unfinished.first_obstacle,'entry');
});

test('B05 checks the first obstacle, isolates teaching examples and excludes repeat/fault/lost sessions', () => {
  const predicted = first({prediction:{A:'none',B:'entry'}});
  const [a,b] = sample().sessions;
  const summary = {group:'B',first_use:true,evidence_kind:'simulation',first_obstacle:'unknown',elapsed_ms:null};
  const batch = packet([a,b,{...a,session_id:code(8),first_use:false},
    {...a,session_id:code(9),evidence_kind:'example'},
    {...summary,participant_id:code(10),session_id:code(10),outcome:'fault'},
    {...summary,participant_id:code(11),session_id:code(11),outcome:'lost'}]);
  const r = first({state:predicted.state,batch});
  assert.deepEqual(r.simulation.map(row => row.total),[1,1]);
  assert.deepEqual(r.simulation.map(row => row.repeat),[1,0]);
  assert.deepEqual([r.simulation[1].fault,r.simulation[1].lost],[1,1]);
  assert.deepEqual(r.simulation[0].first_miss,{session_id:code(2),predicted:'none',actual:'format',
    event:{action:'save',at_ms:6500}});
  assert.equal(r.simulation[0].median_entry_ms,2200);
  assert.equal(r.examples[0].total,1);
  assert.equal(r.a22.requesters,0);
  assert.deepEqual(r.a22.packet.events.map(e => e.id),[code(2),code(6),code(10),code(11)]);
  assert.ok(r.a22.packet.events.every(e => e.kind === 'simulated'));
  assert.throws(() => first({state:r.state,prediction:{A:'format',B:'entry'}}));
  assert.deepEqual(first({state:clone(r.state),batch}),r);
});

test('withdrawal removes linked rows and survives old packet replay in B05 and A22', () => {
  const [a,b] = sample().sessions;
  const alias = code(20);
  const batch = packet([{...a,participant_id:alias},b,{...a,participant_id:alias,session_id:code(21)}]);
  const r = first({batch});
  const removed = first({state:r.state,withdraw:[code(21)]});
  assert.deepEqual(removed.state.review.withdrawn,[code(2),alias,code(21)]);
  assert.deepEqual(removed.a22.packet.withdrawn,[code(2)]);
  assert.equal(removed.simulation[0].first_miss,null);
  assert.equal(removed.state.review.sessions.length,1);
  assert.deepEqual(first({state:clone(removed.state),batch}),removed);
  assert.deepEqual(first({state:removed.state,batch:packet([],[alias])}),removed);
  const board = A22.empty();
  const counts = [r,removed,r].map(x => A22.importB05(board,x.a22.packet).records);
  assert.deepEqual(counts,[2,1,1]);
  assert.equal(A22.summarizeB05(board).requesters,0);
  const prior = first({withdraw:[alias]});
  const reordered = first({state:prior.state,batch});
  assert.equal(reordered.a22.records,1);
  assert.equal(reordered.simulation[0].attempts,0);
  assert.deepEqual(reordered.a22.packet.withdrawn,[]);
});

test('withdrawal in the first request never exposes a new session ID to A22', () => {
  const [a,b] = sample().sessions;
  const alias = code(730);
  const fresh = {...a,participant_id:alias};
  const batch = packet([fresh,b]);
  for (const id of [alias,fresh.session_id]) {
    const together = first({batch,withdraw:[id]});
    const inline = first({batch:packet(batch.sessions,[id])});
    assert.deepEqual(together.a22.packet,inline.a22.packet);
    assert.deepEqual(together.a22.packet.withdrawn,[]);
    assert.deepEqual(together.a22.packet.events.map(e => e.id),[b.session_id]);
    assert.deepEqual(together.state.review.withdrawn,[fresh.session_id,alias]);
    assert.deepEqual(first({state:together.state,batch}),together);
  }
});

test('mixed withdrawal forwards prior exports only, even when a new row links a prior session', () => {
  const [a,b] = sample().sessions;
  const alias = code(731), linked = code(732);
  const prior = packet([{...a,participant_id:alias},b]);
  const initial = first({batch:prior});
  const once = first({state:initial.state,withdraw:[b.session_id]});
  const fresh = {...b,session_id:code(733),participant_id:code(734)};
  const batch = packet([{...a,session_id:linked,participant_id:alias},fresh]);
  const removed = first({state:once.state,batch,withdraw:[linked,fresh.participant_id]});
  assert.deepEqual(removed.a22.packet.withdrawn,[a.session_id,b.session_id]);
  assert.deepEqual(removed.a22.packet.events,[]);
  assert.deepEqual(first({state:removed.state,batch:prior}),removed);
  assert.deepEqual(first({state:removed.state,batch}),removed);
  const board = A22.empty();
  assert.deepEqual([initial,once,removed,initial].map(x => A22.importB05(board,x.a22.packet).records),[2,1,0,0]);
});

test('conflicting rows, human data, forged origins and invalid traces are atomic errors', () => {
  const [a] = sample().sessions;
  const r = first(review.example);
  const saved = clone(r.state);
  const secret = 'DO_NOT_ECHO';
  for (const change of [
    {session_id:secret}, {participant_id:secret}, {name:secret}, {evidence_kind:'observed',consent:true},
    {evidence_kind:'reported'}, {allow_analysis:true}, {first_obstacle:'entry'},
    {events:[{action:'export',at_ms:1},{action:'save',at_ms:0}]}, {reported:'entry'},
    {session_id:'a16'+'0'.repeat(20)+'1'}, {origin:'A16'}, {events:[{action:secret,at_ms:1}]}
  ]) {
    assert.throws(() => first({state:r.state,batch:packet([{...a,...change}])}),e => !e.message.includes(secret));
  }
  assert.throws(() => first({state:r.state,withdraw:[secret]}),e => !e.message.includes(secret));
  assert.throws(() => first({state:r.state,batch:{...sample(),[secret]:true}}),e => !e.message.includes(secret));
  const altered = clone(saved);
  altered.review.sessions[0].evidence_kind = 'observed';
  assert.throws(() => first({state:altered}));
  altered.checksum = seal(altered.review);
  assert.throws(() => first({state:altered}));
  assert.throws(() => first({state:submit().state}));
  assert.deepEqual(r.state,saved);
  assert.deepEqual(first({state:saved}),r);
});

test('a full B05 withdrawal list can still be passed back and prevents stale data revival', () => {
  const withdrawn = Array.from({length:5000},(_,i) => code(i+1));
  const initial = first(review.example);
  const removed = first({state:initial.state,withdraw:withdrawn});
  const replayed = first({state:clone(removed.state),batch:sample()});
  assert.deepEqual(replayed,removed);
  assert.equal(replayed.a22.records,0);
  assert.deepEqual(replayed.a22.packet.withdrawn,[code(2),code(6)]);
  assert.equal(replayed.state.review.withdrawn.length,5000);
  assert.throws(() => first({state:replayed.state,withdraw:[code(5001)]}));
});

test('the bilingual walkthrough works across JSON-only calls without retaining a withdrawn trace', () => {
  const walk = require('../examples/people/run.cjs');
  const output = walk((name,args) => {
    const tool = [human,review].find(t => t.name === name);
    return clone(tool.invoke(clone(args)));
  });
  assert.deepEqual(output.callbacks,['accepted','duplicate','accepted','late']);
  assert.deepEqual(output.callback_totals,[1,1]);
  assert.deepEqual(output.records,[2,1,1]);
  assert.equal(output.resumes,1);
  assert.equal(output.requesters,0);
  assert.equal(output.missed_obstacles_after_replay,0);
  assert.ok(!JSON.stringify(output).includes(code(2)));
});
