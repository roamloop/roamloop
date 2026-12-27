"use strict";
// A per-call view of an input schema. The canonical catalog and server responses
// are never overwritten. Push only local, top-level $defs out of the prompt.
const {dict}=require("./validate.cjs");
const has=(object,key)=>Object.hasOwn(object,key);
const size=value=>Buffer.byteLength(JSON.stringify(value));
const pointer=k=>k.replaceAll("~","~0").replaceAll("/","~1");
const localDialect="https://json-schema.org/draft/2020-12/schema";
const fixed=new Set(["type","enum","const","multipleOf","maximum","exclusiveMaximum","minimum",
  "exclusiveMinimum","maxLength","minLength","pattern","maxItems","minItems","uniqueItems",
  "minContains","maxContains","maxProperties","minProperties","required","dependentRequired",
  "title","description","default","deprecated","readOnly","writeOnly","examples","format",
  "contentEncoding","contentMediaType","$comment","x-mcp-header"]);
const controls=new Set(["$id","$anchor","$dynamicAnchor","$dynamicRef","$recursiveAnchor",
  "$recursiveRef","$vocabulary","id","definitions"]);
const singles=new Set(["items","additionalProperties","additionalItems","unevaluatedItems",
  "unevaluatedProperties","contentSchema","propertyNames","contains","if","then","else","not"]);
const multis=new Set(["oneOf","anyOf","allOf","prefixItems"]);
const maps=new Set(["properties","patternProperties","dependentSchemas"]);
function trim(schema){
  const skip=reason=>({schema,removed:[],skip:reason});
  if(!dict(schema)||!has(schema,"$defs"))return {schema,removed:[],skip:null};
  if(!dict(schema.$defs))return skip("invalid_defs");
  const refs=new Map(),root=Symbol("root");
  // Even anchors nested inside an otherwise unreachable resource affect scope.
  // Refuse the entire projection whenever an identifier or extension intervenes.
  let seen=0;
  function walk(x,owner,top=false){
    if(++seen>50000)throw Error("size");
    if(typeof x==="boolean")return;
    if(!dict(x))throw Error("non_schema");
    for(const [k,v] of Object.entries(x)){
      if(fixed.has(k))continue;
      if(controls.has(k))throw Error("alternate_scope");
      if(k==="$schema"){
        if(!top||v!==localDialect)throw Error("other_dialect");
      }else if(k==="$defs"){
        if(!top)throw Error("nested_defs");
      }else if(k==="$ref"){
        if(typeof v!=="string"||!v.startsWith("#/$defs/")||v.includes("%")||/~(?![01])/.test(v))
          throw Error("other_reference");
        const name=v.split("/")[2].replaceAll("~1","/").replaceAll("~0","~");
        if(!has(schema.$defs,name))throw Error("missing_target");
        // A pointer into an annotation or the $defs map itself needs more analysis.
        if(v.split("/").length!==3)throw Error("deep_reference");
        refs.get(owner).add(name);
      }else if(singles.has(k))walk(v,owner);
      else if(multis.has(k)&&Array.isArray(v))for(const el of v)walk(el,owner);
      else if(maps.has(k)&&dict(v))for(const el of Object.values(v))walk(el,owner);
      else throw Error("other_keyword");
    }
  }
  try{
    refs.set(root,new Set());
    walk(schema,root,true);
    for(const [name,node] of Object.entries(schema.$defs)){
      refs.set(name,new Set());walk(node,name);
    }
  }catch(e){return skip(e.message)}
  const reachable=new Set([root]);
  for(const n of reachable)for(const k of refs.get(n))reachable.add(k);
  const removed=Object.keys(schema.$defs).filter(k=>!reachable.has(k));
  if(!removed.length)return {schema,removed,skip:null};
  const next={...schema,$defs:{...schema.$defs}};
  for(const k of removed)delete next.$defs[k];
  if(!Object.keys(next.$defs).length)delete next.$defs;
  return {schema:next,removed:removed.map(k=>"/$defs/"+pointer(k)),skip:null};
}
function manifest(item){
  const out={name:item.name};
  if(item.description!==undefined)out.description=item.description;
  out.inputSchema=item.inputSchema;
  return out;
}
function view(item){
  const before=manifest(item);
  const t=trim(before.inputSchema);
  const after={...before,inputSchema:t.schema};
  return {before,after,removed:t.removed,skip:t.skip,bytes:size(before),trimmedBytes:size(after)};
}
function directory(groups){
  // Grouping keeps the identity even when two servers export a tool of the same name.
  return Object.fromEntries(groups.map(([key,items])=>[key,items.map(t=>t.name)]));
}
function notes(schema){
  const fields=Object.entries(schema?.properties??{}),required=schema?.required??[];
  const unique=[];
  for(const [key,s] of fields){
    const important=["enum","const","minimum","exclusiveMinimum","maximum","exclusiveMaximum","pattern","minLength",
      "maxLength","minItems","maxItems","oneOf","anyOf","allOf","$ref"].filter(k=>dict(s)&&has(s,k));
    if(important.length)unique.push([key,...important]);
  }
  return {required,fieldRules:unique,closed:schema?.additionalProperties===false,
    undocumentedRequired:required.filter(k=>!schema.properties?.[k]?.description)};
}
module.exports={trim,view,directory,manifest,size,notes,pointer};
