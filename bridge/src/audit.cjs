"use strict";
const {rank}=require("./catalog.cjs");
const {guard,InputError}=require("./validate.cjs");

// The detailed cases come from witness.cjs. Reuse those exact checks, including
// the passing base, so the first example and the per-tool evidence agree.
function firstWitness(rows,details){
  const found=details.findIndex(d=>d.witnesses.cases.length);
  const checked=details.filter(d=>d.witnesses.available).length;
  const counts={checked,unavailable:details.length-checked};
  if(found<0)return {status:checked?"not_found":"unavailable",...counts};
  const {id,witnesses:{base,cases}}=details[found];
  return {status:"found",...counts,id,inputSchemaPath:rows[found].path+"/inputSchema",base,...cases[0]};
}

const readVerbs=new Set("read get describe list inspect fetch find lookup search query view".split(" "));
const writes=new Set("delete remove update add create set edit put patch clear write move send drop".split(" "));
const generic=new Set("by for from with of a an the all single many one id ids key name info data details api mcp".split(" "));
const words=s=>s.normalize("NFKC").replace(/([a-z])([A-Z])/g,"$1 $2").toLowerCase().match(/[a-z0-9]+|[\u3400-\u9fff]+/g)??[];

// These are name/metadata cues. A description alone cannot establish a role.
// Ignore a name with conflicting verbs, and avoid matching generic field names.
function role(row){
  const {entry:e,raw}=row;
  if(e.kind!=="mcp")return;
  const parts=words(e.name.split(/__+|[.:/]/).at(-1));
  const verb=parts[0],tail=parts.slice(1);
  if(tail.some(w=>writes.has(w)||readVerbs.has(w)))return;
  if(verb==="delete"&&e.read_only!==true&&tail.length)
    return {kind:"delete",entry:e,terms:new Set([...tail,...words(e.description)])};
  if(e.read_only===false||raw.annotations?.destructiveHint===true)return;
  if(writes.has(verb)||(!readVerbs.has(verb)&&e.read_only!==true))return;
  const subject=(readVerbs.has(verb)?tail:parts).filter(w=>!generic.has(w)&&w.length>1&&!/^\d+$/.test(w));
  if(subject.length)return {kind:"reader",entry:e,subject};
}

const limit=3,maxQueries=24,maxExamples=6;
function siblingRisk(book,query){
  guard(query===undefined||!!query.trim(),"Give a non-empty read query.");
  const result={method:"lookup_tool",limit,mode:query?"provided":"generated",status:"no_pairs",
    ...(query?{query}:{}),queriesTested:0,queriesFailed:0,readersSkipped:0,readerNotRanked:0,deleteNotShown:0,
    readerTruncated:0,shorterOnly:0,bothVisible:0,examples:[]};
  if(book.sources.some(s=>s.partial||s.warnings))return {...result,status:"partial_catalog"};
  const roles=book.rows.map(role).filter(Boolean);
  const deletions=roles.filter(item=>item.kind==="delete");
  const cache=new Map();
  for(const {kind,entry,subject} of roles){
    if(kind!=="reader")continue;
    const siblings=deletions.filter(d=>d.entry.source===entry.source&&subject.some(w=>d.terms.has(w)));
    if(!siblings.length)continue;
    const task=query??"read "+subject.join(" ");
    if(!cache.has(task)){
      if(cache.size>=maxQueries){result.readersSkipped++;continue}
      // Rank once using the exact lookup_tool path. Only a reader that actually
      // appears beyond the cutoff can be counted as dropped by truncation.
      try{cache.set(task,rank(book,task,book.rows.length).candidates)}
      catch(error){
        if(!(error instanceof InputError))throw error;
        cache.set(task,null);
        result.queriesFailed++;
      }
    }
    const candidates=cache.get(task);
    if(!candidates){result.readersSkipped++;continue}
    const index=candidates.findIndex(c=>c.id===entry.id);
    if(index<0){result.readerNotRanked++;continue}
    const top=candidates.slice(0,limit);
    const deleteIndex=top.findIndex(c=>siblings.some(d=>d.entry.id===c.id));
    if(deleteIndex<0){result.deleteNotShown++;continue}
    const state=index>=limit?"readerTruncated":deleteIndex<index?"shorterOnly":"bothVisible";
    result[state]++;
    const reader=candidates[index];
    const deletion=siblings.find(d=>d.entry.id===top[deleteIndex].id);
    result.examples.push({state,query:task,
      sharedSubject:subject.filter(w=>deletion.terms.has(w)),
      reader:{id:reader.id,position:index+1,rank:reader.rank,score:reader.score,
        unknown:reader.unknown,declaredReadOnly:entry.read_only},
      deleteNamed:{id:deletion.entry.id,position:deleteIndex+1,declaredReadOnly:deletion.entry.read_only},
      cutThroughTie:top.length===limit&&top.at(-1).rank===candidates[limit]?.rank,
      top:top.map(({id,rank,score,unknown})=>({id,rank,score,unknown}))});
  }
  result.queriesTested=cache.size-result.queriesFailed;
  if(cache.size)result.status=result.readersSkipped?"incomplete":"checked";
  const priority={readerTruncated:0,shorterOnly:1,bothVisible:2};
  result.examples.sort((a,b)=>priority[a.state]-priority[b.state]);
  result.examples=result.examples.slice(0,maxExamples);
  return result;
}
module.exports={firstWitness,siblingRisk};
