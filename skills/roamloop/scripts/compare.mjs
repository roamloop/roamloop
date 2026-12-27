// SPDX-License-Identifier: Apache-2.0
// Deliberately read only local JSON files. Never load an MCP catalog or execute a proposed tool.
import {load, requireOK} from './local.mjs'
import './engine.js'

const usage = 'node scripts/compare.mjs --demo | CASE.json [BEFORE.json] AFTER.json'
function overview(report){
  const counts={PASS:0, FAIL:0, UNKNOWN:0}
  for(const x of report.rows)counts[x.verdict]++
  return {verdict:report.verdict,counts}
}
function compare([suite, ...runs],demo){
  requireOK(suite?.version==='case.v1' && !('results' in suite) && runs.every(Array.isArray))
  const results=runs.map(rows=>RoamLoop.grade(suite,rows))
  const after=results.at(-1)
  const before=runs.length===2 ? results[0]:null
  const output={schema:'roamloop.result-diff.v1',example:demo,cases:after.rows.length,
    ...(before ? {before:overview(before)} : {}), after:overview(after),
    regressed:[],repaired:[],lost_evidence:[],gained_evidence:[],attention:[]}
  after.rows.forEach((r,i)=>{
    const previous=before?.rows[i]
    const checks=[]
    r.checks.forEach((c,j)=>{
      const b=previous?.checks[j]
      if(c.verdict!=='PASS' || b && b.verdict!==c.verdict){
        checks.push({check:j+1,rule:c.rule,...(b?{before:b.verdict}:{}),after:c.verdict,reason:c.reason})
      }
      if(!b || b.verdict===c.verdict)return
      const field=c.verdict==='UNKNOWN'?'lost_evidence':b.verdict==='UNKNOWN'?'gained_evidence':
          c.verdict==='FAIL'?'regressed':'repaired'
      if(output[field].at(-1)!==r.id)output[field].push(r.id)
    })
    if(checks.length)output.attention.push({id:r.id,checks})
  })
  return output
}

try{
  const args=process.argv.slice(2)
  const demo=args.length===1 && args[0]==='--demo'
  if(args.length===1 && ['--help','-h'].includes(args[0]))console.log(usage)
  else {
    requireOK(demo || ([2,3].includes(args.length) && args.every(k=>!k.startsWith('-'))))
    const files=demo ? ['case.v1','before','after'].map(k=>new URL('../assets/'+k+'.json',import.meta.url)):args
    const result=compare(files.map(load),demo)
    console.log(JSON.stringify(result,null,2))
    process.exitCode={PASS:0,FAIL:1,UNKNOWN:3}[result.after.verdict]
  }
} catch {
  console.error(JSON.stringify({error:'Use one case.v1 contract and one or two result arrays in regular UTF-8 JSON files up to 1 MiB each.',usage}))
  process.exitCode=2
}
