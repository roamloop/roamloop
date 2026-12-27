"use strict";
// A small stdio surface bound to one manifest at process start. Catalog data
// deliberately stays out of the system instructions and tool descriptions.
const {guard}=require("./validate.cjs");
const {rank,check}=require("./catalog.cjs");
const str=n=>({type:"string",minLength:1,maxLength:n});
const tool=str(1024);
const request=(properties,required=[])=>({type:"object",properties,required,additionalProperties:false});
function bound(ctx){
  guard(ctx.catalog,"Route mode needs --catalog with a local manifest.");
  guard(!ctx.catalog.sources.some(s=>s.partial||s.warnings),"Complete the catalog or review its warnings in catalog_audit.");
  return ctx.catalog;
}
function peek(t){
  const {source,kind,id,read_only}=t.entry;
  return {source,kind,id,readOnly:read_only,inputSupported:t.contract.supported,...t.projection.before};
}
function menu(book){
  const repeated=Object.fromEntries([...book.names].filter(([,t])=>t.length>1).map(([name,rows])=>
    [name,rows.map(t=>t.entry.id)]));
  return {index:book.index,...(Object.keys(repeated).length?{repeated}:{})};
}
function choose(a,ctx){
  const book=bound(ctx);
  guard(!a.task||!a.tool,"Use task or tool, not both.");
  guard(!a.limit||a.task,"Limit applies to task search.");
  if(a.tool)return {results:[peek(book.find(a.tool))]};
  if(!a.task)return menu(book);
  const r=rank(book,a.task,a.limit??3);
  return {status:r.status,total:r.matches,leaders:r.leaders,cutThroughTie:r.cutThroughTie,
    results:r.candidates.map(c=>({rank:c.rank,...peek(book.byId.get(c.id))}))};
}
function prepare(a,ctx){
  const book=bound(ctx), t=book.find(a.tool), result=check(t,a.arguments);
  const e=t.entry;
  const request=result.valid===true && e.kind==="mcp"?
    {method:"tools/call",params:{name:e.name,arguments:a.arguments}}:null;
  return {source:e.source,id:e.id,invoked:false,input:result,request};
}
module.exports=[
 {name:"lookup_tool",description:"{} lists names by source. Give task for keyword search, or tool for one exact name or qualified ID. Returns input contracts.",
  inputSchema:request({task:str(4096),tool,limit:{type:"integer",minimum:1,maximum:5}}),
  example:{},invoke:choose},
 {name:"tool_trial",description:"Check arguments against the input contract. Valid MCP inputs get a request preview. No dispatch.",
  inputSchema:request({tool,arguments:{type:"object"}},["tool","arguments"]),
  example:{tool:"parcel_info",arguments:{id:"03"}},invoke:prepare}
];
