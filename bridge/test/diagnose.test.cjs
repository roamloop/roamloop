"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {spawnSync}=require("node:child_process");
const {join}=require("node:path");
const {trim}=require("../src/projection.cjs");
const {build}=require("../src/catalog.cjs");
const reg=require("../src/registry.cjs");
const api=reg("tools",{});
const {catalog,...patch}=api.details("catalog_patch").example;
const run=(name,params={})=>api.call(name,{catalog,...structuredClone(params)});
const form=(name,inputSchema,description="lookup")=>({name,inputSchema,description});
const schema={type:"object",properties:{q:{type:"integer",minimum:1,maximum:5}},additionalProperties:false};
const manifest={tools:[form("quantity",schema)]};
function unpack(root,key){return key.replaceAll("~1","/").replaceAll("~0","~")}
function apply(doc,operations){
  const copy=structuredClone(doc);
  for(const op of operations){
    const path=op.path.slice(1).split("/").map(k=>unpack(copy,k)),last=path.pop();
    const into=path.reduce((p,k)=>p[k],copy);
    if(op.op==="test")assert.deepEqual(into[last],op.value);
    else {
      assert.ok(["add","replace"].includes(op.op));
      if(op.op==="replace")assert.ok(Object.hasOwn(into,last));
      into[last]=op.value;
    }
  }
  return copy;
}
function invoices(){
  const get={operationId:"invoice",description:"Find invoices",parameters:[
    {in:"query",name:"id",required:true,schema:{type:"integer",minimum:1}}
  ],responses:{200:{description:"OK"}}};
  return {openapi:"3.1.0",info:{title:"Example",version:"1"},paths:{"/invoice":{get}}};
}
test("index is names only, lookup returns the original object, trim retains defaults and references",async()=>{
  const raw=structuredClone(catalog);
  const fast=await run("catalog_index");
  assert.deepEqual(fast.index,{local:["parcel_info","parcel_history","dispatch"]});
  const res=await run("lookup_tool",{tool:"parcel_info"});
  assert.deepEqual(res.results[0].tool,catalog.tools[0]);
  const slim=await run("lookup_tool",{tool:"parcel_info",mode:"trim"});
  assert.deepEqual(slim.results[0].removed,["/$defs/label"]);
  assert.deepEqual(Object.keys(slim.results[0].tool.inputSchema.$defs),["key"]);
  const audit=await run("catalog_audit");
  assert.equal(audit.inputSupported,3);
  assert.ok(audit.beforeBytes>audit.trimmedBytes);
  assert.equal(audit.review[0].reason,"identical_description");
  assert.deepEqual(raw,catalog);
});
test("counterexamples really cross only the named rule",async()=>{
  const args={id:"x7",unit:"g"};
  const r=await run("tool_trial",{tool:"parcel_info",arguments:args,witnesses:true});
  assert.equal(r.input.valid,true);
  const w=r.witnesses.cases.find(x=>x.keyword==="enum");
  assert.equal(w.erase,"/properties/unit/enum");
  assert.equal((await run("tool_trial",{tool:"parcel_info",arguments:w.request})).input.valid,false);
  const revised=structuredClone(catalog);
  delete revised.tools[0].inputSchema.properties.unit.enum;
  assert.equal((await run("tool_trial",{catalog:revised,tool:"parcel_info",arguments:w.request})).input.valid,true);
});
test("reachable definitions remain intact even with escaped names, cycles and chains",()=>{
  const schema={type:"object",$defs:{"x/y":{$ref:"#/$defs/x~0y"},"x~y":{type:"integer"},
    old:{$ref:"#/$defs/older"},older:{$ref:"#/$defs/old"}},properties:{x:{$ref:"#/$defs/x~1y"}}};
  assert.deepEqual(trim(schema).removed,["/$defs/old","/$defs/older"]);
  assert.deepEqual(Object.keys(trim(schema).schema.$defs),["x/y","x~y"]);
  for(const instruction of [{$anchor:"a"},{$id:"resource"},{$ref:"#other"},{$ref:"external"},{$ref:"#/$defs/missing"},
      {$ref:"#/$defs/foo%2Fbar"},{$ref:"#/$defs/x/deep"},{customSchema:true},{$defs:{x:{}}}]){
    const copy=structuredClone(schema);copy.$defs.old=instruction;
    assert.ok(trim(copy).skip);
    assert.equal(trim(copy).schema,copy);
  }
});
test("patch rehearse, commit in a copy, replay and reject a reordered twin",async()=>{
  const result=await run("catalog_patch",patch);
  assert.equal(result.applied,false);
  assert.equal(result.meaningChecked,false);
  assert.equal(result.before.passed,3);assert.equal(result.after.passed,4);
  const updated=apply(catalog,result.patch);
  const fresh=await run("catalog_replay",{catalog:updated,...result.replay});
  assert.equal(fresh.sha256,result.previewHash);
  assert.equal(fresh.passed,4);
  assert.throws(()=>apply({tools:[catalog.tools[1],catalog.tools[0]]},result.patch));
  assert.equal(catalog.tools[0].description,"Parcel details");
});
test("rule patches must exercise the field and isolate the new boundary",async()=>{
  const valid={tool:"quantity",arguments:{q:3},valid:true};
  const invalid={tool:"quantity",arguments:{q:1},valid:false};
  const args={catalog:manifest,tool:"quantity",field:"q",attribute:"minimum",value:2,tests:[valid,invalid]};
  const result=await run("catalog_patch",args);
  assert.equal(result.after.passed,2);assert.deepEqual(result.improved,[2]);
  await assert.rejects(run("catalog_patch",{...args,value:6}),/accepted example/);
  await assert.rejects(run("catalog_patch",{...args,attribute:"enum",value:["only"],tests:[{...valid,arguments:{}},invalid]}),/accepted example/);
  await assert.rejects(run("catalog_patch",{...args,tests:[valid,{...invalid,arguments:{q:"x"}}]}),/solely/);
  const shared=structuredClone(manifest);shared.tools[0].inputSchema.properties.alias={$ref:"#/properties/q"};
  await assert.rejects(run("catalog_patch",{...args,catalog:shared}),/share/);
});
test("partial pages, unavailable inputs and write verbs cannot score as a routing success",async()=>{
  let r=await run("catalog_replay",{catalog:{...catalog,nextCursor:"next"},tests:[{task:"missing thing",expected:null}]});
  assert.equal(r.passed,0);assert.equal(r.partial,true);
  const t={...manifest.tools[0],annotations:{readOnlyHint:true}};
  r=await run("catalog_patch",{catalog:{tools:[t]},tool:"quantity",value:"Cannot delete quantities",tests:[{task:"delete quantities",expected:"quantity"}]});
  assert.equal(r.after.passed,0);
  t["x-capability"]={read_only:false};
  await assert.rejects(run("catalog_index",{catalog:{tools:[t]}}),/Conflicting/);
  const unsupported=form("opaque",{type:"object",custom:true});
  r=await run("tool_trial",{catalog:{tools:[unsupported]},tool:"opaque",arguments:{}});
  assert.equal(r.input.valid,null);assert.ok(r.input.errors.length);
});
test("two sources can share a name, disambiguate with ID and locate CLI errors in the bundle",async()=>{
  const servers={red:manifest,green:{commands:[{name:"quantity",options:[{name:"id",type:"integer",required:true}]}]}};
  const opts={catalog:{servers}};
  const o=await run("catalog_index",opts);
  assert.equal(o.duplicateNames[0].ids.length,2);
  await assert.rejects(run("lookup_tool",{...opts,tool:"quantity"}),/shared/);
  const check=await run("tool_trial",{...opts,tool:"green:cli:quantity",arguments:{id:"x"}});
  assert.equal(check.input.valid,false);
  assert.ok(check.input.errors[0].source.startsWith("#/servers/green/commands/0"));
  const normalized={schema:"capability-catalog/1",tools:[{...manifest.tools[0],id:"alpha:openapi:quantity",source:"alpha",kind:"openapi"}]};
  const row=await run("catalog_audit",{catalog:normalized});
  assert.equal(row.sources[0].key,"alpha");assert.deepEqual(row.details[0].issues,["source_openapi_required"]);
});
test("exact routes do not silently resolve to unrelated operation IDs",async()=>{
  const doc=invoices();
  doc.paths["/other"]={post:{operationId:"GET /invoice",responses:{}}};
  await assert.rejects(run("lookup_tool",{catalog:doc,tool:"GET /invoice"}),/shared/);
  const first=await run("lookup_tool",{catalog:doc,tool:"local:openapi:invoice"});
  assert.equal(first.results[0].route,"GET /invoice");
  doc.paths["/other"].post.operationId="invoice";
  const second=await run("lookup_tool",{catalog:doc,tool:"GET /invoice"});
  assert.equal(second.results[0].route,"GET /invoice");
});
test("OpenAPI costs, location, output-only syntax, and source paths are preserved",async()=>{
  const doc=invoices(),op=doc.paths["/invoice"].get;
  op["x-capability"]={offline:false,cost:15,input_kind:"json"};
  op.responses[200].content={"application/json":{schema:{type:"string",format:"uuid"}}};
  const options={catalog:{servers:{remote:doc}}};
  const r=await run("lookup_tool",{...options,task:"free offline invoice"});
  assert.equal(r.results.length,0);
  const check=await run("tool_trial",{...options,tool:"invoice",arguments:{id:0}});
  assert.equal(check.input.valid,false);
  assert.equal(check.input.errors[0].source,"#/servers/remote/paths/~1invoice/get/parameters/0/schema");
  const change=await run("catalog_patch",{...options,tool:"invoice",value:"Invoice lookup",tests:[{task:"invoice",expected:"invoice"}]});
  assert.equal(change.patch.at(-1).path,"/servers/remote/paths/~1invoice/get/description");
  assert.equal(apply(options.catalog,change.patch).servers.remote.paths["/invoice"].get.description,"Invoice lookup");
});
test("CLI options and YAML keep validation separate from execution",async()=>{
  const doc="commands:\n  - name: report\n    options:\n      - name: count\n        type: integer\n        minimum: 1\n        required: true\n";
  const row=await run("tool_trial",{catalog:doc,tool:"report",arguments:{count:2}});
  assert.equal(row.input.valid,true);assert.equal(row.invoked,false);
  await assert.rejects(run("catalog_index",{catalog:"tools: []\ntools: []\n"}),/duplicate keys/);
  assert.throws(()=>build({mcpServers:{}}),/launch/);
});
test("compact commands work with a catalog and JSON arguments",()=>{
  function cli(command,...rest){
    const r=spawnSync(process.execPath,[join(__dirname,"../bin/roamloop.cjs"),command,...rest,
      "--catalog",join(__dirname,"../examples/tools/parcels.json")],{encoding:"utf8"});
    assert.equal(r.status,0,r.stderr);return JSON.parse(r.stdout);
  }
  const input=cli("index");
  assert.equal(input.local[0],"parcel_info");
  assert.equal(cli("trim").tools[0].inputSchema.$defs.label,undefined);
  assert.equal(cli("lookup","parcel_info").results[0].id,"local:mcp:parcel_info");
  assert.equal(cli("check","parcel_info","--json",'{"id":"A"}').input.valid,false);
  assert.equal(cli("audit").tools,3);
});
