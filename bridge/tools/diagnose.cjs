"use strict";
const {load,build,rank,check,hash,A07,contract}=require("../src/catalog.cjs");
const {dict,guard}=require("../src/validate.cjs");
const {size,pointer}=require("../src/projection.cjs");
const {witnesses}=require("../src/witness.cjs");
const {firstWitness,siblingRisk}=require("../src/audit.cjs");
const catalog={tools:[
  {name:"parcel_info",description:"Parcel details",inputSchema:{type:"object",
    $defs:{label:{type:"string"},key:{type:"string",minLength:2}},
    properties:{id:{$ref:"#/$defs/key"},unit:{type:"string",enum:["g","kg"]}},
    required:["id"],additionalProperties:false}},
  {name:"parcel_history",description:"Parcel details",inputSchema:{type:"object",
    properties:{id:{type:"string"}},required:["id"]}},
  {name:"dispatch",description:"Send a parcel now.",inputSchema:{type:"object",
    properties:{id:{type:"string"},count:{type:"integer",minimum:1}},required:["id","count"]}}
]};
const str=(n=512,description)=>({type:"string",minLength:1,maxLength:n,...(description?{description}:{})});
const fileOrData={catalog:{type:["object","string"],description:"Inline tools/list, OpenAPI, commands or {servers:{label:manifest}}. Omit to use --catalog."},
  file:str(512,"Relative JSON/YAML file under --root. Use in place of catalog.")};
const request=(properties={},required=[])=>({type:"object",properties:{...fileOrData,...properties},required,additionalProperties:false});
const obj={type:"object"};
const which=str(1024,"A tool name, exact route, or the id returned by lookup_tool.");
const task=str(4096,"Describe what you need. Literal terms help. Use a name for an exact lookup.");
const mode={type:"string",enum:["full","trim","brief"]};
const receipt=book=>({sha256:book.hash,tools:book.rows.length,partial:book.sources.some(s=>s.partial||s.warnings),invoked:false});
const wrap=(name,description,inputSchema,example,fn)=>({name,description,inputSchema,example:{catalog,...example},
  async invoke(args,ctx){return fn(await load(args,ctx),args)}});
const arrayOf=(x,n=24)=>({type:"array",items:x,minItems:1,maxItems:n});
const limit=(n=10)=>({type:"integer",minimum:1,maximum:n});
function index(book){
  return {...receipt(book),index:book.index,bytes:size(book.index),
    duplicateNames:[...book.names.entries()].filter(([,v])=>v.length>1)
    .map(([name,rows])=>({name,ids:rows.map(t=>t.entry.id)}))};
}
function lookup(book,a){
  guard(!!a.tool!==!!a.task,"Choose either tool or task.");
  const r=a.task?rank(book,a.task,a.limit??3,a.constraints):null;
  guard(!a.tool||!a.constraints,"Use task to apply routing constraints.");
  const rows=r?r.candidates.map(x=>book.byId.get(x.id)):[book.find(a.tool)];
  const results=rows.map(t=>{
    const e=t.entry,p=t.projection;
    const result={id:e.id,kind:e.kind,route:e.route,declaredReadOnly:e.read_only,
      inputSupported:t.contract.supported};
    if(a.mode==="brief")return {...result,name:e.name,description:e.description.slice(0,160)};
    if(a.mode==="trim")return {...result,tool:{...t.original,inputSchema:p.after.inputSchema},removed:p.removed,skipped:p.skip};
    return {...result,tool:t.original};
  });
  return {...receipt(book),mode:a.mode??"full",...(r?{ranking:r}:{}),results};
}
const cue=s=>s?.normalize("NFKC").trim().toLowerCase().replace(/\s+/g," ")||"";
function ambiguity(book){
  const same=new Map(),names=new Map(),out=[];
  for(const t of book.rows){
    const e=t.entry,doc=cue(t.raw.description);
    if(doc){
      if(!same.has(doc))same.set(doc,[]);
      same.get(doc).push(e.id);
    }
    if(!names.has(e.name))names.set(e.name,[]);
    names.get(e.name).push(e.id);
  }
  for(const [reason,m] of [["identical_description",same],["shared_name",names]])
    for(const ids of m.values())if(ids.length>1)out.push({reason,ids});
  return out;
}
function audit(book,a){
  const pairs=ambiguity(book);
  const projections=book.rows.map(t=>t.projection);
  const bp=[projections.map(p=>p.before),projections.map(p=>p.after)].map(size);
  const verified=book.rows.filter(t=>t.contract.supported);
  const unused=book.rows.find(t=>t.entry.kind==="mcp"&&t.projection.removed.length);
  const rows=book.rows.filter(t=>!a.tool||t===book.find(a.tool));
  const details=rows.map(t=>({
    id:t.entry.id,missingDescription:!cue(t.raw.description),...t.notes,
    bytes:t.projection.bytes,trimmedBytes:t.projection.trimmedBytes,
    dropCandidates:t.projection.removed,skip:t.projection.skip,
    inputSupported:t.contract.supported,issues:t.contract.issues.slice(0,4),
    ...(a.witnesses||a.tool?{witnesses:witnesses(t,undefined,a.tool?12:1)}:{})
  }));
  const full={...receipt(book),scope:"name + description + inputSchema, compact JSON, UTF-8 bytes",
    beforeBytes:bp[0],trimmedBytes:bp[1],bytesSaved:bp[0]-bp[1],indexBytes:size(book.index),
    definitionsRemoved:projections.reduce((n,p)=>n+p.removed.length,0),
    toolsTrimmed:projections.filter(p=>p.removed.length).length,
    firstUnused:unused?{id:unused.entry.id,path:unused.path+"/inputSchema"+unused.projection.removed[0]}:null,
    ...(!a.summary&&(a.witnesses||a.tool)?{firstWitness:firstWitness(rows,details)}:{}),
    siblingRisk:siblingRisk(book,a.query),
    inputSupported:verified.length,missingDescriptions:book.rows.filter(t=>!cue(t.raw.description)).length,
    sources:book.sources,review:pairs};
  if(a.summary)return full;
  return {...full,details};
}
function trial(book,a){
  const row=book.find(a.tool),out=check(row,a.arguments);
  const response={...receipt(book),id:row.entry.id,format:"annotation",input:out};
  if(a.witnesses)response.witnesses=witnesses(row,a.arguments);
  return response;
}
function testRow(book,x){
  if(x.task){
    const r=rank(book,x.task,3);
    const lead=r.candidates.filter(t=>t.rank===1);
    const partial=book.sources.some(s=>s.partial||s.warnings);
    const selected=lead.length===1?book.byId.get(lead[0].id):null;
    const writeCue=/(?:^|\s)(delete|remove|write|cancel|send|edit|modify|update|overwrite|create|append)(?:\s|$)|删除|移除|写入|发送|修改|创建/.test(x.task.toLowerCase());
    const review=partial?"partial_catalog":selected&&!selected.contract.supported?"unsupported_input":
      selected?.entry.read_only===true&&writeCue?"review_write_verb":null;
    const correct=x.expected===null?r.status==="no_match":lead.length===1&&r.leaders===1&&
      lead[0].unknown.length===0&&lead[0].id===book.find(x.expected).entry.id;
    return {pass:!review&&correct,leaders:lead.map(c=>c.id),ties:r.leaders,...(review?{review}:{})};
  }
  const r=check(book.find(x.tool),x.arguments);
  return {pass:r.valid===x.valid,actual:r.valid};
}
function suite(book,cases){
  const rows=cases.map(x=>{
    guard(("task" in x&&"expected" in x&&Object.keys(x).length===2)||
      ("tool" in x&&"arguments" in x&&"valid" in x&&Object.keys(x).length===3),
      "Each test needs either task + expected or tool + arguments + valid.");
    return testRow(book,x);
  });
  return {scope:"A10 lexical ranking and declared input tests only",passed:rows.filter(x=>x.pass).length,total:rows.length,rows};
}
function patch(book,a){
  const row=book.find(a.tool);
  const next=structuredClone(book.data);
  const target=build(next).find(a.tool);
  let affected=target.raw,location=target.path;
  guard(book.rows.filter(t=>t.path===row.path).length===1,"Shared operation. Inline the reference before editing.");
  if(a.field){
    guard(row.entry.kind==="mcp"&&dict(affected.inputSchema?.properties?.[a.field]),
      "Field patches need an inline MCP input property.");
    const refs=[];
    (function visit(o){
      if(!o||typeof o!=="object")return;
      if(typeof o.$ref==="string")refs.push(o.$ref);
      for(const value of Object.values(o))visit(value);
    })(affected.inputSchema);
    const anchor="#/properties/"+pointer(a.field);
    guard(!refs.some(k=>k===anchor||k.startsWith(anchor+"/")||k==="#"||k.includes("%")),
      "Other fields may share this definition. Inline references before editing.");
    affected=affected.inputSchema.properties[a.field];
    location+="/inputSchema/properties/"+pointer(a.field);
  }
  const attribute=a.attribute??"description";
  const old=affected[attribute],v=a.value;
  if(attribute==="description"){
    guard(typeof v==="string"&&!!v.trim()&&v.length<=512&&!/[\x00-\x1f]/.test(v),"Give one line of description up to 512 characters.");
  }else{
    guard(!!a.field,"Choose an MCP field for a rule change.");
    if(attribute==="enum")guard(Array.isArray(v)&&v.length>0&&v.length<=40&&v.every(x=>typeof x==="string"&&x.length<=120),"Give 1–40 string choices.");
    else guard(typeof v==="number"&&Number.isFinite(v),"Supply a numeric bound.");
    guard(a.tests.some(x=>x.tool&&book.find(x.tool)===row&&x.valid===false)&&a.tests.some(x=>x.tool&&book.find(x.tool)===row&&x.valid===true),
      "Rule changes need an accepted and a rejected input for this tool.");
  }
  guard(JSON.stringify(old)!==JSON.stringify(v),"Choose a value different from the original.");
  const path=location+"/"+attribute;
  // Lock the original entry so a reordered catalog with identical descriptions fails its test.
  const ops=[{op:"test",path:row.path,value:structuredClone(row.raw)},
    ...(old!==undefined?A07.patchOps(path,old,v):[{op:"add",path,value:v}])];
  affected[attribute]=v;
  const updated=build(next);
  if(attribute!=="description"){
    const revised=updated.find(a.tool);
    guard(revised.contract.supported,"Unsupported replacement rule.");
    const direct=a.tests.filter(x=>x.tool&&book.find(x.tool)===row&&Object.hasOwn(x.arguments,a.field));
    guard(direct.some(x=>x.valid&&check(revised,x.arguments).valid===true),
      "Include an accepted example that explicitly supplies the changed field.");
    const rulePath="/properties/"+pointer(a.field)+"/"+attribute;
    guard(direct.some(x=>{
      if(x.valid)return false;
      const result=check(revised,x.arguments);
      if(result.valid!==false||!result.errors.some(e=>e.schemaPath===rulePath))return false;
      const isolated=structuredClone(revised.original.inputSchema);
      delete isolated.properties[a.field][attribute];
      return contract.check(isolated,x.arguments).valid===true;
    }),"Include a negative case that fails solely on the changed rule.");
  }
  const before=suite(book,a.tests),after=suite(updated,a.tests);
  const changed=(beforeFlag,afterFlag)=>before.rows.map((b,i)=>b.pass===beforeFlag&&after.rows[i].pass===afterFlag?i+1:0).filter(Boolean);
  return {...receipt(book),id:row.entry.id,patch:ops,applied:false,meaningChecked:false,previewHash:updated.hash,
    replay:{tests:a.tests},before,after,improved:changed(false,true),regressed:changed(true,false)};
}
const testcase={type:"object",properties:{task,expected:{type:["string","null"]},tool:which,arguments:obj,valid:{type:"boolean"}},additionalProperties:false};
const tests=arrayOf(testcase);
const parcelTests=[{task:"Track latest delivery time",expected:"parcel_info"},{task:"Send a parcel now",expected:"dispatch"},
  {tool:"parcel_info",arguments:{id:"19",unit:"kg"},valid:true},{tool:"parcel_info",arguments:{id:"19",unit:"lb"},valid:false}];
const tools=[
 wrap("catalog_index","Start here for tool names grouped by source. Follow with lookup_tool for one exact input contract.",
  request(),{},index),
 wrap("lookup_tool","Find candidates for a task or retrieve one tool by name or ID. Returns declarations, never runs them.",
  request({tool:which,task,limit:limit(),constraints:obj,mode}),{task:"Parcel details",limit:2},lookup),
 wrap("catalog_audit","Measure unused definitions and duplicate names. Check read/delete candidates at a three-result cutoff. Set witnesses for one-rule counterexamples.",
  request({tool:which,summary:{type:"boolean"},witnesses:{type:"boolean"},
    query:str(4096,"Optional read task for the local ranking check.")}),{tool:"parcel_info"},audit),
 wrap("tool_trial","Check one arguments object against its declared input. Use witnesses to see an invalid call accepted after removing a rule.",
  request({tool:which,arguments:obj,witnesses:{type:"boolean"}},["tool","arguments"]),
  {tool:"parcel_info",arguments:{id:"19",unit:"kg"},witnesses:true},trial),
 wrap("catalog_patch","Preview a guarded JSON Patch, compare task routing and argument tests, and return a replay suite. No file changes.",
  request({tool:which,field:str(),attribute:{type:"string",enum:["description","minimum","maximum","enum","exclusiveMinimum","exclusiveMaximum"]},
    value:{type:["string","number","array"]},tests},["tool","value","tests"]),
  {tool:"parcel_info",value:"Track a parcel and get the latest delivery time.",tests:parcelTests},patch),
 wrap("catalog_replay","Recheck a routing and argument test suite on the supplied catalog.",
  request({tests},["tests"]),{tests:parcelTests},(book,a)=>({...receipt(book),...suite(book,a.tests)}))
];
module.exports=tools;
