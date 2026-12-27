'use strict';
// Each call starts a new local CLI process. Only JSON and the latest snapshots cross the boundary.
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const cli = path.resolve(__dirname,'../../bin/roamloop.cjs');
function callCli(name, args) {
  const text = execFileSync(process.execPath,[cli,'call',name],{
    input:JSON.stringify(args),encoding:'utf8',maxBuffer:2*1024*1024
  });
  return JSON.parse(text);
}

function run(call = callCli) {
  let job = call('human_task',{op:'submit',slots:3,deadline:10});
  const step = (op,options={}) => {
    job = call('human_task',{op,state:job.state,...options});
    return job;
  };
  const second = {job:job.job,id:'d2',slot:2,choice:'B',completed:false};
  const first = {job:job.job,id:'d1',slot:1,choice:'A',completed:true};
  const third = {job:job.job,id:'d3',slot:3,choice:'B',completed:true};
  const callbacks = [
    step('callback',{to:2,event:second}).callback.kind,
    step('callback',{to:3,event:second}).callback.kind,
    step('callback',{to:7,event:first}).callback.kind,
    step('callback',{to:10,event:third}).callback.kind
  ];
  const status = step('status').status;
  step('resume');
  step('resume'); // Retry the same local receipt.
  const { batch } = require('./trace.json');
  let review = call('first_use',{prediction:{A:'none',B:'entry'}});
  review = call('first_use',{state:review.state,task:job.state,batch});
  const miss = review.simulation[0].first_miss;
  const before = review.a22.records;
  review = call('first_use',{state:review.state,withdraw:[miss.session_id]});
  const after = review.a22.records;
  review = call('first_use',{state:review.state,batch});
  return {
    evidence_kind:review.evidence_kind,callbacks,status,resumes:job.resumes,result:job.result,
    callback_totals:review.callbacks.map(group => group.total),
    missed_obstacles_after_replay:review.simulation[0].missed_obstacles,
    records:[before,after,review.a22.records],requesters:review.a22.requesters
  };
}
if (require.main === module) process.stdout.write(JSON.stringify(run(),null,2)+'\n');
module.exports = run;
