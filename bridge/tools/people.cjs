'use strict';
const { createHash } = require('node:crypto');
const engine = require('../src/engine.cjs');
const { guard: check, validate, InputError } = require('../src/validate.cjs');
const A16 = engine('A16', 'engine.js');
const B05 = engine('B05', 'core.js');
const A22 = engine('A22', 'core.js');

const object = (properties, required = []) => ({ type: 'object', properties, required, additionalProperties: false });
const choice = (...values) => ({ type: 'string', enum: values });
const integer = (minimum, maximum) => ({ type: 'integer', minimum, maximum });
const opaque = description => ({ type: 'object', description });
const minute = integer(0, 240);
const code = { type:'string', pattern:'^[0-9a-f]{24}$' };
const isReserved = id => /^a160{12}/.test(id);
const isDelivery = id => typeof id === 'string' && /^d[1-9][0-9]{0,5}$/.test(id);
function fields(value, allowed, required = []) {
  check(value && typeof value === 'object' && !Array.isArray(value) &&
    required.every(k => Object.hasOwn(value,k)) && Object.keys(value).every(k => allowed.includes(k)),
    '请核对必填项并移除额外字段 / Check required fields and remove unexpected keys.');
}

// Check accidental edits across clients, even when a client reorders JSON keys.
// This is a checksum only. The caller owns the latest snapshot.
const checksum = body => createHash('sha256').update(B05.stable(body)).digest('hex');
function snapshot(key, body) {
  return { [key]: body, checksum: checksum(body) };
}
function unpack(key, state) {
  fields(state, [key,'checksum'], [key,'checksum']);
  const body = state[key];
  check(body && typeof body === 'object' && !Array.isArray(body) &&
    typeof state.checksum === 'string' && state.checksum === checksum(body),
    '快照校验失败，请传回完整 state / Pass the unchanged state from the last call.');
  return structuredClone(body);
}

const settings = {
  version: integer(1,999999), slots: integer(1,12), deadline: integer(4,120),
  points: integer(0,10000), seed: integer(0,99999),
  scenario: choice('custom','split','silent','partial','reordered','complete')
};
const callbackProperties = {
  job: { type:'string', pattern:'^export-v[1-9][0-9]{0,5}$', description:'Use job from submit, e.g. export-v1.' },
  id: { type:'string', pattern:'^d[1-9][0-9]{0,5}$', description:'Synthetic delivery code d1 to d999999. Reuse it on retries.' },
  slot: integer(1,12), choice: choice('A','B'), completed: { type:'boolean' }
};
const taskState = opaque('Unchanged human_task.state, including tape and checksum.');
const taskSchema = object({
  op: choice('submit','callback','status','resume','cancel'), state: taskState, ...settings,
  to: { ...minute, description:'Absolute virtual arrival/query minute. The deadline itself is late.' },
  event: object(callbackProperties, Object.keys(callbackProperties))
}, ['op']);

// A delivery says whether the task finished. It contains no obstacle or click evidence.
function callbackSessions(sessions) {
  return sessions.map(row => ({...row, first_obstacle:'unknown'}));
}

function readTask(state) {
  const tape = unpack('tape',state);
  fields(tape,['schema_version','project_id','evidence_kind','config','events','cursor']);
  const c = A16.config(tape.config);
  check(A22.equal(c,tape.config) && ['task_id','requirement','a','b'].every(k => c[k] === A16.defaults[k]),
    '仅支持内置导出任务 / Use the built-in export task.');
  A16.parse(tape); // Check all entries, including any future scripted events.
  const future = e => e.at > tape.cursor;
  check(tape.events.every(e => e.kind !== 'deliver' || isDelivery(e.id)) &&
    A22.equal(tape.events.filter(future),A16.schedule(c).filter(future)),
    '回执代号或预排事件无效 / Invalid callback code or scheduled event.');
  return tape;
}
function runTask(args) {
  const { op, to, event } = args;
  let tape;
  if (op === 'submit') {
    fields(args,['op','to',...Object.keys(settings)]);
    const { op: ignored, to: start = 0, ...config } = args;
    // Default to waiting for caller-supplied callbacks. Scripts are opt-in.
    tape = A16.tape({scenario:'custom',...config},undefined,start);
  } else {
    const keys = op === 'callback' ? ['op','state','to','event'] : ['op','state','to'];
    fields(args,keys,op === 'callback' ? ['state','event'] : ['state']);
    tape = readTask(args.state);
    check(to === undefined || to >= tape.cursor,
      '时间不能倒退，最大 240 分钟 / Use the current minute or a later one up to 240.');
    if (to !== undefined) tape.cursor = to;
  }
  const { config, events, cursor } = tape;
  const job = 'export-v' + config.version;
  let observed = A16.replay(tape);
  let update = null;
  if (op === 'callback') {
    check(event.job === job,'回执任务不符 / Use the job from this submission.');
    const { id, slot, choice, completed } = event;
    update = { kind:'deliver', at:cursor, id, slot, choice, completed };
  } else if (op === 'resume' && observed.outbox !== 'sent') {
    check(observed.outbox === 'pending','仅完成或到期后可恢复 / Wait for completion or expiry before resume.');
    update = { kind:'resume', at:cursor };
  } else if (op === 'cancel' && observed.state !== 'cancelled') {
    check(observed.state === 'open','仅等待中可取消 / Only an open task can be cancelled.');
    update = { kind:'cancel', at:cursor };
  }
  if (update) {
    // Same-minute arrivals already in the tape win. Never backdate a callback.
    const i = events.findIndex(e => e.at > cursor);
    events.splice(i < 0 ? events.length : i,0,update);
    observed = A16.replay(tape);
  }
  const { accepted, slots, choices, sessions, closed_at, duplicates, archived, outbox, resumes, action } = observed;
  const callback = op === 'callback' ? observed.history.findLast(e => e.id === event.id) : null;
  return {
    evidence_kind:'simulation', job, status:observed.state, cursor, deadline:config.deadline,
    max_points:slots * config.points, accepted, slots, missing:slots-accepted, choices,
    sessions:callbackSessions(sessions),
    closed_at, duplicates, archived, archive:observed.archive, callback, outbox, resumes,
    result:action && { receipt:action.receipt, decision:action.decision, choices:action.choices, missing:action.missing },
    state:snapshot('tape',tape)
  };
}

const obstacle = choice('entry','format','save','none');
const prediction = object({ A:obstacle, B:obstacle },['A','B']);
const stage = choice(...B05.stages);
const kind = choice('simulation','example');
const action = object({action:choice(...B05.actions),at_ms:integer(0,86400000)},['action','at_ms']);
const session = object({
  session_id:code, participant_id:code, group:choice('A','B'), evidence_kind:kind,
  first_use:{type:'boolean'}, first_obstacle:stage, outcome:choice(...B05.outcomes),
  elapsed_ms:{type:['integer','null'],minimum:0,maximum:86400000},
  events:{type:'array',maxItems:1000,items:action}, reported:stage,
  origin:{const:'B05'}, delivery_min:{const:null}, consent:{const:false}, allow_analysis:{const:false}
},['session_id','participant_id','group','evidence_kind','first_use','first_obstacle','outcome','elapsed_ms']);
const codes = {type:'array',maxItems:5000,items:code};
const batch = object({
  schema_version:{const:'1.0'}, project_id:{const:'B05'}, task_id:{const:'export'}, version:{const:1},
  sessions:{type:'array',maxItems:1000,items:session}, withdrawn:codes, withdrawalGroup:kind
},[...Object.keys(B05.task),'sessions']);
const reviewSchema = object({
  prediction:{...prediction,description:'Initial forecast only. Default A=none, B=entry.'},
  state:opaque('Unchanged first_use.state, including the withdrawal list. Keep the newest copy.'),
  task:{...taskState,description:'Pass human_task.state for export v1. Callbacks have unknown obstacles and never score predictions.'},
  batch:{...batch,description:'Native B05 export v1 packet with synthetic codes only. No real observations or contact data.'},
  withdraw:{...codes,description:'Retire synthetic session or profile codes and linked sessions before importing new rows.'}
});
function lock(predicted, at = new Date().toISOString()) {
  const input = B05.guess(predicted.A,predicted.B,'simulation');
  return B05.lock({...input,created_at:at},at);
}
function saveReview(s) {
  const { A, B } = s.lock.input.predictions;
  return {
    ...B05.payload(s), prediction:{A:A.first_obstacle,B:B.first_obstacle}, locked_at:s.lock.frozen_at,
    sharedWithdrawn:s.sharedWithdrawn, withdrawalScopes:s.withdrawalScopes
  };
}
function validOrigin(r) {
  if (r.origin === 'B05') return !isReserved(r.session_id) && !isReserved(r.participant_id);
  const slot = Number(r.session_id.slice(3));
  return r.origin === 'A16' && slot >= 1 && slot <= 12 && r.group === (slot % 2 ? 'A' : 'B') &&
    r.first_use && r.delivery_min < 120 && r.reported === 'unknown' &&
    (r.first_obstacle === 'unknown' || (r.outcome === 'closed' && r.first_obstacle === 'entry'));
}
function restoreReview(state) {
  const data = unpack('review',state);
  const { prediction:predicted, locked_at, sharedWithdrawn, withdrawalScopes, ...payload } = data;
  validate(prediction,predicted);
  check(typeof locked_at === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(locked_at),
    '预测时间无效 / Invalid prediction time.');
  check(payload.project_id === 'B05' && Array.isArray(payload.sessions) &&
    payload.sessions.every(r => r && kind.enum.includes(r.evidence_kind)),
    '仅支持合成复核 / Restore a synthetic review.');
  const s = B05.restoreState(lock(predicted,locked_at),payload,sharedWithdrawn,withdrawalScopes);
  check(A22.equal(data,saveReview(s)) && s.sessions.every(validOrigin),
    '快照字段不符 / Inconsistent review state.');
  // Older snapshots used the A16 fixture's entry label for unfinished deliveries.
  for (const row of s.sessions) if (row.origin === 'A16') row.first_obstacle = 'unknown';
  return s;
}
function report(s, source, origin = 'B05') {
  return B05.report(s,source,origin).map(r => {
    const { group, attempts, total, completed, abandoned, closed, lost, fault, repeat,
      stages, small, known, hits, misses, visible_traces, median_entry_ms } = r;
    const first = misses.length ? s.sessions.find(x => x.session_id === misses[0]) : null;
    return {
      group, attempts, total, completed, abandoned, closed, lost, fault, repeat, stages, small,
      known, hits, visible_traces, median_entry_ms, missed_obstacles:misses.length,
      first_miss:first && { session_id:first.session_id, predicted:s.lock.input.predictions[group].first_obstacle,
        actual:first.first_obstacle, event:B05.evidence(first) }
    };
  });
}
function runReview(args) {
  check(!args.state || !args.prediction,'预测已锁定 / Supply prediction only on a new review.');
  let s = args.state ? restoreReview(args.state) : B05.create(lock(args.prediction || { A:'none', B:'entry' }));
  const board = A22.empty();
  A22.importB05(board,B05.demand(s));
  // Retire codes against the previous result. New rows in this call have never reached A22.
  if (args.withdraw?.length) {
    s = B05.add(s,{...B05.task,sessions:[],withdrawn:args.withdraw});
  }
  if (args.task) {
    const tape = readTask(args.task);
    check(tape.config.version === 1,'首次使用仅支持 export v1 / Use export v1 for first-use review.');
    const { sessions } = A16.replay(tape);
    s = B05.add(s,{ ...A16.header, config:tape.config, sessions:callbackSessions(sessions) });
  }
  if (args.batch) {
    // The adapter reserves the A16 namespace even for synthetic profile aliases.
    check(args.batch.sessions.every(r => !isReserved(r.session_id) && !isReserved(r.participant_id)),
      '此代号保留给回执 / Pick a code outside the reserved A16 range.');
    s = B05.add(s,args.batch);
  }
  const packet = B05.demand(s);
  const summary = A22.importB05(board,packet);
  const review = saveReview(s);
  return {
    evidence_kind:'simulation', prediction:review.prediction,
    simulation:report(s,'simulation'),
    callbacks:B05.rows(s,'simulation','A16').length ? report(s,'simulation','A16') : [],
    examples:B05.rows(s,'example').length ? report(s,'example') : [],
    a22:{ ...summary, packet }, state:snapshot('review',review)
  };
}

function tool(name, description, inputSchema, example, run) {
  return { name, description, inputSchema, example, invoke(args) {
    validate(inputSchema,args);
    try { return run(args); }
    catch (error) {
      if (error instanceof InputError) throw error;
      // The three engines use plain Error with fixed validation messages.
      if (error.constructor === Error && !error.code) throw new InputError(error.message);
      throw new InputError('请检查输入或重新载入快照 / Check the input and restore the last snapshot.');
    }
  }};
}
module.exports = [
  tool('human_task',
    '离线模拟导出入口委托。Submit a simulated export task. Pass the latest state for callback, status, cancel or resume. Advance with to. No people, network or payments.',
    taskSchema,require('../examples/people/task.json'),runTask),
  tool('first_use',
    '复核首次导出受阻与撤回。Review simulated first use. Keep the latest state. Human task callbacks stay separate. Only eligible B05 simulations reach A22. No real demand.',
    reviewSchema,require('../examples/people/trace.json'),runReview)
];
