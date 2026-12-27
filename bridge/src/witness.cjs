"use strict";
const {dict}=require("./validate.cjs");
const {contract}=require("./catalog.cjs");
const {pointer,size}=require("./projection.cjs");
const checked=(s,a)=>contract.check(s,a).valid;
const own=(s,k)=>Object.hasOwn(s,k);
function propose(schema){
  let fuel=2048;
  function make(s,d=0){
    if(--fuel<=0||d>10||!dict(s))return null;
    if(own(s,"const"))return s.const;
    if(s.enum?.length)return s.enum[0];
    if(own(s,"default"))return s.default;
    if(s.$ref?.startsWith("#/$defs/"))return make(schema.$defs?.[s.$ref.slice(8).replaceAll("~1","/").replaceAll("~0","~")],d+1);
    if(s.anyOf||s.oneOf)return make((s.anyOf??s.oneOf)[0],d+1);
    switch([s.type].flat()[0]){
      case "object":return Object.fromEntries((s.required??[]).slice(0,40).map(k=>[k,make(s.properties?.[k],d+1)]));
      case "array":return Array.from({length:Math.min(5,s.minItems??0)},()=>make(s.items,d+1));
      case "string":return s.pattern==="^="?"=1":"x".repeat(Math.min(s.maxLength??60,Math.max(1,s.minLength??1),60));
      case "integer":case "number":return Math.min(s.maximum??1e6,Math.max(s.minimum??0,(s.exclusiveMinimum??-1)+1));
      case "boolean":return true;
      default:return null;
    }
  }
  return make(schema);
}
function variants(field){
  const edits=[];
  for(const k of ["enum","const","minimum","maximum","exclusiveMinimum","exclusiveMaximum",
                   "minLength","maxLength","minItems","maxItems","pattern","type"]){
    if(!own(field,k))continue;
    let v;
    if(k==="enum"||k==="const"){
      const vs=k==="enum"?field[k]:[field[k]];
      v=typeof vs[0]==="number"?Math.max(...vs.slice(0,40))+1:
        typeof vs[0]==="boolean"?!vs[0]:"outside_enum";
    }else if(k==="minimum"||k==="exclusiveMinimum")v=field[k]-(k==="minimum"?1:0);
    else if(k==="maximum"||k==="exclusiveMaximum")v=field[k]+(k==="maximum"?1:0);
    else if(k==="minLength"||k==="pattern")v="";
    else if(k==="maxLength")v="x".repeat(Math.min(120,field[k]+1));
    else if(k==="minItems")v=[];
    else if(k==="maxItems")v=Array(Math.min(12,field[k]+1)).fill("");
    else v=[field.type].flat().includes("string")?2:"x";
    if(typeof v==="number"&&!Number.isSafeInteger(v)&&Number.isInteger(v))continue;
    edits.push([k,v]);
  }
  return edits;
}
// A counterexample must cross the precise boundary after erasing ONE keyword.
// Failing to find a witness never gives permission to remove a keyword.
function witnesses(row,base,limit=12){
  const schema=row.original.inputSchema;
  if(!row.contract.supported||row.entry.kind!=="mcp"||size(schema)>65000)
    return {available:false,reason:"Requires a supported MCP input up to 65 kB.",cases:[]};
  if(!base){
    const options=[propose(schema),{},row.card?.request];
    base=options.find(a=>dict(a)&&size(a)<=4096&&checked(schema,a)===true);
  }
  if(!dict(base)||size(base)>4096||checked(schema,base)!==true)
    return {available:false,reason:"Supply a passing input of up to 4096 bytes.",cases:[]};
  const cases=[];
  let tries=0;
  function save(caseName,example,changed,at,key){
    if(cases.length>=limit||++tries>120)return;
    if(checked(schema,example)!==false||checked(changed,example)!==true)return;
    cases.push({keyword:key,field:caseName,erase:at,request:example,original:false,afterErasure:true});
  }
  if(schema.required?.length){
    const changed={...schema};delete changed.required;
    for(const k of schema.required.slice(0,8)){
      const input={...base};delete input[k];
      save(k,input,changed,"/required","required");
    }
  }
  if(schema.additionalProperties===false){
    const changed={...schema};delete changed.additionalProperties;
    save("extra_field",{...base,extra_field:1},changed,"/additionalProperties","additionalProperties");
  }
  // Demonstrate limits before generic type mismatches on large manifests.
  for(const pass of [0,1])for(const [k,field] of Object.entries(schema.properties??{})){
    if(!dict(field))continue;
    for(const [key,v] of variants(field)){
      if(Number(key==="type")!==pass)continue;
      const copy={...field};delete copy[key];
      const changed={...schema,properties:{...schema.properties,[k]:copy}};
      save(k,{...base,[k]:v},changed,"/properties/"+pointer(k)+"/"+key,key);
      if(cases.length>=limit||tries>=120)return {available:true,base,cases};
    }
  }
  return {available:true,base,cases};
}
module.exports={witnesses,propose};
