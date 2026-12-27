"use strict";
const {dict,validate,guard}=require("./validate.cjs");
const {outputMax}=require("./context.cjs");
const groups={
  tools:require("../tools/diagnose.cjs"),
  work:require("../tools/work.cjs"),
  body:require("../tools/body.cjs"),
  people:require("../tools/people.cjs"),
};
function registry(group,ctx){
  guard(!group||group==="route"||Object.hasOwn(groups,group),"Choose tools, route, work, body or people.");
  const rows=Object.entries(group==="route"?{route:require("./route.cjs")}:groups).filter(([k])=>!group||k===group)
    .flatMap(([key,items])=>items.map(t=>({...t,group:key})));
  const map=new Map(rows.map(t=>[t.name,t]));
  guard(map.size===rows.length,"Duplicate local tool.");
  function descriptor(t){
    return {name:t.name,description:t.description,inputSchema:t.inputSchema,
      annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false}};
  }
  function find(name){guard(map.has(name),"Unknown local tool. List tools first.");return map.get(name)}
  return {
    has:name=>map.has(name),
    keys:[...map.keys()],
    list:()=>({tools:rows.map(descriptor)}),
    details:name=>{const t=find(name);return {...descriptor(t),group:t.group,example:t.example}},
    async call(name,args){
      const t=find(name);
      const result=await t.invoke(validate(t.inputSchema,args),ctx);
      guard(dict(result),"Expected a structured tool result.");
      const serialized=JSON.stringify(result);
      guard(Buffer.byteLength(serialized)<=outputMax,"Result exceeds 2 MiB. Use a smaller input.");
      return JSON.parse(serialized);
    }
  };
}
module.exports=registry;
