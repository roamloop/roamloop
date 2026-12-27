"use strict";
// Usage is internal to this study. Only pinned manifest bytes are read.
const {readFileSync}=require("node:fs");
const {join}=require("node:path");
const {createHash}=require("node:crypto");
const registry=require("../../bridge/src/registry.cjs");
const C=require("../../bridge/src/catalog.cjs");
const {witnesses}=require("../../bridge/src/witness.cjs");
const sources=require("./records/sources.json");
const cases=require("./cases.json");
const sha=raw=>createHash("sha256").update(raw).digest("hex");
const one=(doc,key)=>({[key]:doc});
function read(folder){
  const servers={};
  for(const item of sources){
    const raw=readFileSync(join(folder,item.key+".json"));
    if(sha(raw)!==item.sha256)throw Error("Unexpected capture: "+item.key);
    servers[item.key]=JSON.parse(raw);
  }
  return C.build({servers});
}
function send(data){process.stdout.write(JSON.stringify(data))}
async function main(){
  const [mode,folder]=process.argv.slice(2);
  if(mode==="verify"){
    const {catalogs,results}=JSON.parse(readFileSync(0,"utf8"));
    const candidates=Object.fromEntries(catalogs.map(t=>[t.name,t.inputSchema]));
    send(results.map(([name,args])=>Object.hasOwn(candidates,name)?C.contract.check(candidates[name],args).valid:null));
    return;
  }
  const book=read(folder),api=registry("tools",{catalog:book});
  if(book.names.size!==book.rows.length)throw Error("This fixture uses distinct names.");
  for(const [id,en,zh,key,request] of cases){
    if(C.check(book.find(key),request).valid!==true)throw Error(id+" is not a passing control");
  }
  if(mode==="views"){
    send({index:book.index,full:book.rows.map(t=>t.projection.before),trim:book.rows.map(t=>t.projection.after)});
  }else if(mode==="audit"){
    const audit=await api.call("catalog_audit",{summary:true});
    const rows=[];
    for(const t of book.rows){
      const {name,id,kind,source}=t.entry;
      const w=witnesses(t);
      rows.push({name,id,source,kind,phase1:t.classic,phase2:t.contract.supported,removed:t.projection.removed,
        original:t.projection.bytes,trim:t.projection.trimmedBytes,example:w.available,examples:w.cases});
    }
    const patches=[],rankings=[];
    for(const [caseId,en,zh,name,expected] of cases){
      for(const [lang,task] of [["en",en],["zh",zh]]){
        const found=await api.call("lookup_tool",{task,limit:5,mode:"brief"});
        const r=found.ranking;
        const tested=await api.call("tool_trial",{tool:name,arguments:expected});
        if(!tested.input.valid)throw Error("Invalid reference request");
        rankings.push({caseId,lang,expected:name,top:r.candidates.map(c=>c.name),ties:r.leaders,
          ranked:r.candidates.find(c=>c.name===name)?.rank??null,cutTie:r.cutThroughTie});
      }
    }
    for(const {target,value,tasks} of require("./edits.json")){
      const labels=cases.filter(([k])=>tasks.includes(k));
      if(labels.length!==tasks.length||labels.length<2)throw Error("Patch references unknown test");
      const tests=labels.flatMap(([,en,zh,name])=>[{task:en,expected:name},{task:zh,expected:name}]);
      const before=book.find(target).raw.description;
      const result=await api.call("catalog_patch",{tool:target,value,tests});
      patches.push({target,originalHash:sha(before),edit:value,path:result.patch.at(-1).path,
        tasks:labels.map(([k])=>k),before:result.before,after:result.after,
        improved:result.improved,regressed:result.regressed});
    }
    send({audit,rows,rankings,patches});
  }else throw Error("Choose views, audit or verify");
}
main().catch(e=>{process.stderr.write(e.message+"\n");process.exitCode=1});
