"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const {spawnSync}=require("node:child_process");
const {join}=require("node:path");
const {build}=require("../src/catalog.cjs");
const registry=require("../src/registry.cjs");
const fixture=require("../examples/tools/parcels.json");
const base=join(__dirname,"..");
const local=input=>registry("route",{catalog:build(input)});
const message=(id,method,params)=>({jsonrpc:"2.0",id,method,params});

test("the two-tool menu carries no user-supplied fields in its declarations",async()=>{
  const api=local(fixture);
  assert.deepEqual(api.keys,["lookup_tool","tool_trial"]);
  assert.ok(!JSON.stringify(api.list()).includes("parcel"));
  assert.ok(Buffer.byteLength(JSON.stringify(api.list()))<1600);
  assert.equal((await api.call("lookup_tool",{})).index.local.length,3);
  await assert.rejects(api.call("catalog_audit",{}),/Unknown/);
  for(const bad of [{file:"x"},{catalog:fixture},{limit:1},{tool:"foo",task:"x"},{task:"abc",limit:6}])
    await assert.rejects(api.call("lookup_tool",bad));
});

test("search, fetch the full contract, then check an exact request without execution",async()=>{
  const api=local(fixture);
  const found=await api.call("lookup_tool",{task:"parcel",limit:1});
  assert.equal(found.leaders,2);
  assert.equal(found.cutThroughTie,true);
  const pick=(await api.call("lookup_tool",{tool:"parcel_info"})).results[0];
  assert.deepEqual(pick.inputSchema,fixture.tools[0].inputSchema);
  const bad=await api.call("tool_trial",{tool:pick.id,arguments:{id:"1"}});
  assert.equal(bad.invoked,false);
  assert.equal(bad.input.valid,false);
  assert.equal(bad.request,null);
  const data={id:"12",unit:"g"};
  const r=await api.call("tool_trial",{tool:pick.id,arguments:data});
  assert.equal(r.input.valid,true);
  assert.equal(r.invoked,false);
  assert.deepEqual(r.request,{method:"tools/call",params:{name:"parcel_info",arguments:data}});
});

test("homonyms use source IDs, unknown input support never yields a dispatch envelope",async()=>{
  const other=structuredClone(fixture);
  other.tools[0].inputSchema.$id="urn:local:fixture";
  const api=local({servers:{north:fixture,south:other}});
  const menu=await api.call("lookup_tool",{});
  assert.deepEqual(menu.repeated.parcel_info,["north:mcp:parcel_info","south:mcp:parcel_info"]);
  await assert.rejects(api.call("lookup_tool",{tool:"parcel_info"}),/shared/);
  const r=await api.call("tool_trial",{tool:menu.repeated.parcel_info[1],arguments:{id:"12"}});
  assert.equal(r.input.valid,null);
  assert.equal(r.request,null);
});

test("route is bound to a startup file over stdio",()=>{
  const run=(args,input="")=>spawnSync(process.execPath,[join(base,"bin/roamloop.cjs"),"mcp","--group","route",...args],
    {input,encoding:"utf8",timeout:6000,cwd:base});
  assert.equal(run([]).status,2);
  const lines=[message(1,"initialize",{clientInfo:{name:"probe",version:"1.0"},capabilities:{},protocolVersion:"2025-11-25"}),
    {jsonrpc:"2.0",method:"notifications/initialized"},message(2,"tools/list",{}),
    message(3,"tools/call",{name:"lookup_tool",arguments:{}}),
    message(4,"tools/call",{name:"tool_trial",arguments:{tool:"parcel_info",arguments:{id:"03"}}})];
  const child=run(["--catalog","examples/tools/parcels.json"],lines.map(o=>JSON.stringify(o)).join("\n")+"\n");
  assert.equal(child.status,0,child.stderr);
  const rows=child.stdout.trim().split("\n").map(s=>JSON.parse(s));
  assert.equal(rows.length,4);
  assert.equal(rows[1].result.tools.length,2);
  assert.equal(rows[2].result.structuredContent.index.local.length,3);
  assert.equal(rows[3].result.structuredContent.request.params.arguments.id,"03");
});

test("an OpenAPI operation does not receive an MCP envelope",async()=>{
  const api=local({openapi:"3.0.2",info:{title:"Clock",version:"1.0"},paths:{"/time":{get:{
    operationId:"get_time",responses:{"200":{description:"OK"}}}}}});
  const r=await api.call("tool_trial",{tool:"get_time",arguments:{}});
  assert.equal(r.input.valid,true);
  assert.equal(r.request,null);
});
test("a bound route refuses incomplete pages",async()=>{
  const api=local({...fixture,nextCursor:"more"});
  await assert.rejects(api.call("lookup_tool",{}),/Complete/);
  await assert.rejects(api.call("tool_trial",{tool:"parcel_info",arguments:{id:"12"}}),/Complete/);
});
