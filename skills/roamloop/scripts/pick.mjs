// SPDX-License-Identifier: Apache-2.0
// Rank by the user's order only. No provider names, weights, network calls or implicit trial.
import {load, requireOK} from './local.mjs'
import './engine.js'

const usage = 'node scripts/pick.mjs --demo | --orders | CASE.json FIRST.json [NEXT.json ...]'
const examples = {
  '--demo': ['fs/filesystem.case.v1','fs/filesystem.2.0.1','fs/filesystem.2.1.0'],
  '--orders': ['case.v1','before','after']
}
const substantive = new Set(['exact','tail','largestFirst'])
function choice(suite, files, demo) {
  requireOK(suite?.version === 'case.v1' && !('results' in suite) && Array.isArray(suite.cases))
  requireOK(suite.cases.every(r=>Array.isArray(r.checks) && r.checks.some(c=>substantive.has(c.rule))))
  const candidates=files.map((file,i)=>{
    const rows=load(file)
    requireOK(Array.isArray(rows))
    const {verdict,rows:graded}=RoamLoop.grade(suite,rows)
    const issue=graded.find(r=>r.verdict===verdict)
    const row={position:i+1,verdict}
    if(verdict!=='PASS'){
      row.case=issue.id
      row.checks=issue.checks.flatMap((c,j)=>c.verdict===verdict ?
        [{check:j+1,rule:c.rule,reason:c.reason}] : [])
    }
    return row
  })
  const first=candidates.find(c=>c.verdict!=='FAIL')
  const action=first?.verdict==='PASS'?'select':first?'need_sample':'no_match'
  const next=action==='need_sample' ?
    {position:first.position,case:first.case,missing:[...new Set(first.checks.map(t=>t.rule==='readOnly'?'calls':'items'))]}:null
  return {schema:'roamloop.pick.v1',example:demo,action,
    selected:action==='select'?first.position:null,
    next,passing:candidates.filter(c=>c.verdict==='PASS').map(c=>c.position),candidates}
}
try{
  const args=process.argv.slice(2)
  const demo=args.length===1 && Object.hasOwn(examples,args[0]) ? args[0] : null
  if(args.length===1 && ['--help','-h'].includes(args[0]))console.log(usage)
  else {
    requireOK(demo || (args.length>=2 && args.length<=17 && args.every(p=>!p.startsWith('-'))))
    const [spec,...runs]=demo?examples[demo].map(f=>new URL('../assets/'+f+'.json',import.meta.url)):args
    const out=choice(load(spec),runs,demo)
    if(demo)out.labels=demo==='--demo'?['Filesystem 2.0.1','Filesystem 2.1.0']:['synthetic-before','synthetic-after']
    console.log(JSON.stringify(out,null,2))
    process.exitCode={select:0,no_match:1,need_sample:3}[out.action]
  }
}catch{
  console.error(JSON.stringify({error:'Use a valid case.v1 with exact, tail or largestFirst on every case. Give 1-16 local result arrays in preference order. Each file must be regular UTF-8 JSON up to 1 MiB.',usage}))
  process.exitCode=2
}
