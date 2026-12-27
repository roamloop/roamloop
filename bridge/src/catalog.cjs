"use strict";
const {createHash}=require("node:crypto");
const engine=require("./engine.cjs");
const {shape,dict,guard,InputError}=require("./validate.cjs");
const {pointer,size,view,directory,notes}=require("./projection.cjs");
const A10=engine("A10","engine.js");
const A07=engine("A07","source.cjs");
const A09=engine("A09","core.js");
const contract=engine("A09","contract.js");
const hash=data=>createHash("sha256").update(JSON.stringify(data)).digest("hex");
const text=(x,n=256)=>typeof x==="string"&&x.trim()&&x.length<=n&&!/[\x00-\x1f]/.test(x);
const named=(name,source,kind)=>[source,kind,name].join(":");
function parse(data){
  if(!Buffer.isBuffer(data)&&typeof data!=="string")return shape(data);
  try{return shape(A09.data(new TextDecoder("utf8",{fatal:true}).decode(Buffer.from(data))))}
  catch{throw new InputError("Check JSON or YAML, duplicate keys and UTF-8. Files must fit in 1 MiB.")}
}
function source(doc,key,prefix) {
  guard(dict(doc)&&!doc.mcpServers,"Use a tools/list result, OpenAPI 3 or a CLI specification, not a launch configuration.");
  let cards=null, strictCards=null, original=null, entries, duplicateIds=[];
  try{
    if(doc.openapi){
      // Operation IDs are optional and may have collisions. Keep exact routes.
      cards=A09.inspect(doc);
      if(cards.cards.some(c=>c.errors.length)){
        strictCards=cards.cards;
        // Remove only operation responses in a private copy. Re-inspect the input.
        const requestOnly=structuredClone(doc);
        for(const c of cards.cards){
          const ref=A07.sourceField(requestOnly,{kind:"openapi",route:c.route},0);
          delete ref.entry.responses;
        }
        cards=A09.inspect(requestOnly);
        guard(cards.cards.length===strictCards.length,"The input view changed operation count.");
      }
      const duplicates=cards.cards.map(x=>x.operationId).filter((id,i,a)=>id&&a.indexOf(id)!==i);
      duplicateIds=[...new Set(duplicates)];
      entries=cards.cards.map(c=>{
        const name=c.operationId&&!duplicates.includes(c.operationId)?c.operationId:c.route;
        return {name,kind:"openapi",inputSchema:c.inputSchema??{type:"object"},route:c.route,partial:!!cards.warnings?.length,
          description:[c.summary,c.description,c.operationId,c.route].filter(Boolean).join(" · ").slice(0,8192),
          source:key,id:named(name,key,"openapi"),...c["x-capability"]};
      });
      entries=globalThis.CapabilityDeskCatalog.normalized(entries);
    }else{
      entries=A07.readEntries(doc);
      if(!A07.isCatalog(doc)){
        cards=A09.inspect(doc);
        original=(doc.result??doc).tools;
        for(const e of entries){e.source=key;e.id=named(e.name,key,e.kind)}
      }
    }
  }catch{throw new InputError("Check the manifest, local references, unique names and schema types in "+key+".")}
  guard(entries.length>0&&(!cards||cards.cards.length===entries.length),"No complete tool list. Check the input and its references.");
  const rows=entries.map((e,i)=>{
    const card=cards?.cards[i], item=original?.[i]??e;
    if(strictCards)guard(strictCards[i].route===card.route,"Check shared response pointers.");
    const schema=item.inputSchema;
    const hint=item.annotations?.readOnlyHint;
    if(hint!==undefined)guard(typeof hint==="boolean"&&hint===e.read_only,"Conflicting read-only declarations for a tool.");
    guard(dict(schema),"Expected an object schema for each input.");
    const asSource=A07.isCatalog(doc)?e.source:key;
    const pointerInfo=A07.sourceField(doc,e,i);
    guard(dict(pointerInfo.entry),"Cannot resolve the selected tool.");
    const byCard=!!card&&(e.kind==="openapi"||e.kind==="cli"&&!Object.hasOwn(pointerInfo.entry,"inputSchema"));
    const status=byCard?{supported:!card.errors.length,issues:card.errors.length?["unsupported_operation"]:[]}
      : contract.inspect(schema);
    if(e.kind==="openapi"&&!card){
      status.supported=false;status.issues=["source_openapi_required"];
    }
    if(card&&e.kind==="cli"&&!byCard&&card.errors.some(err=>/metadata|Expected text/.test(err)))
      throw new InputError("Check the command metadata.");
    const projection=view(item);
    return {entry:e,key:asSource,original:item,card,byCard,prefix,index:i,contract:status,projection,
      raw:pointerInfo.entry,path:prefix+pointerInfo.path,notes:notes(schema),
      classic:card?!(strictCards?.[i]??card).errors.length:null};
  });
  return {rows,duplicates:duplicateIds,warnings:cards?.warnings?.length??0};
}
function build(input){
  const data=parse(input);
  guard(dict(data)&&size(data)<=1048576,"Split the input into documents up to 1 MiB.");
  const bundle=Object.hasOwn(data,"servers")&&!data.openapi&&!data.tools&&!data.result;
  const groups=bundle?Object.entries(data.servers??{}):[["local",data]];
  guard(groups.length&&groups.length<=64&&(!bundle||dict(data.servers)),"Use at most 64 named manifests.");
  const all=[],names=new Map(),sources=[];
  for(const [key,doc] of groups){
    guard(/^[a-zA-Z0-9_.-]{1,80}$/.test(key),"Use a short server identifier.");
    guard(!bundle||!A07.isCatalog(doc),"Supply normalized capability catalogs separately.");
    let src;
    try{src=source(doc,key,bundle?"/servers/"+pointer(key):"")}
    catch(e){if(e instanceof InputError)throw e;throw new InputError("Could not resolve a tool or local reference in "+key+".")}
    all.push(...src.rows);
    guard(all.length<=512,"Split the catalog into groups of up to 512 tools.");
    for(const source of new Set(src.rows.map(t=>t.key))){
      const subset=src.rows.filter(t=>t.key===source);
      sources.push({key:source,count:subset.length,partial:subset.some(t=>t.entry.partial),warnings:src.warnings,duplicateOperationIds:src.duplicates});
    }
  }
  const byId=new Map(),grouped=new Map();
  for(const t of all){
    const e=t.entry;
    guard(!byId.has(e.id)&&text(e.source,80)&&!e.source.includes(":")&&text(e.name,512),"Ambiguous tool or source ID.");
    byId.set(e.id,t);
    if(!names.has(e.name))names.set(e.name,[]);
    names.get(e.name).push(t);
    if(!grouped.has(e.source))grouped.set(e.source,[]);
    grouped.get(e.source).push(e);
  }
  const index=directory([...grouped.entries()]);
  function find(s){
    if(byId.has(s))return byId.get(s);
    const matches=all.filter(x=>x.entry.name===s||x.entry.route===s);
    guard(matches.length===1,matches.length?"Name shared by several tools. Use its full ID.":"No such tool. Check catalog_index.");
    return matches[0];
  }
  return {data,hash:hash(data),sources,rows:all,entries:all.map(t=>t.entry),byId,names,find,index};
}
async function load(a,ctx) {
  guard(!("catalog" in a&&"file" in a),"Give a catalog or a relative file, not both.");
  if("catalog" in a)return build(a.catalog);
  if("file" in a)return build(await ctx.readFile(a.file,1048576));
  guard(ctx.catalog,"Pass catalog or file, or start with --catalog.");
  return ctx.catalog;
}
function rank(book,task,limit=5,constraints=null){
  guard(typeof task==="string"&&!!task.trim(),"Supply a specific task.");
  let result;
  try{result=A10.search(task,constraints,book.entries)}
  catch{throw new InputError("Check the task, constraints and manifest.") }
  const {candidates,status,clarify}=result;
  const rows=candidates.slice(0,limit).map(({name,id,rank,score,unknown})=>({id,name,rank,score,unknown}));
  const tied=candidates.filter(x=>x.rank===1).length;
  return {status,clarify,matches:candidates.length,leaders:tied,cutThroughTie:!!(rows.length&&candidates[rows.length]?.rank===rows.at(-1).rank),candidates:rows};
}
function check(t,args){
  if(!t.contract.supported)return {valid:null,errors:t.contract.issues.slice(0,4)};
  if(t.byCard){
    const r=A09.run(t.card,args);
    // A09's dotted labels cannot distinguish a literal "a.b" from nested a/b.
    // When those collide point to the containing operation, not the wrong field.
    const ambiguous=Object.keys(t.card.inputSchema.properties??{}).some(k=>/[.\[\]]/.test(k));
    const errors=r.errors.filter(()=>r.request_valid===false).slice(0,12).map(e=>{
      const raw=ambiguous?null:e.source;
      const source=typeof raw==="string"&&raw.startsWith("#/")?"#"+t.prefix+raw.slice(1):"#"+t.path;
      return {...e,source,sourceScope:raw?"schema":"operation"};
    });
    return {valid:r.request_valid,errors};
  }
  return contract.check(t.original.inputSchema,args);
}
module.exports={build,parse,rank,load,check,hash,A07,A09,A10,contract};
