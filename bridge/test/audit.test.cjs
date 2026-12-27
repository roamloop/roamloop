"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const {spawnSync}=require("node:child_process");
const {join}=require("node:path");
const fs=require("node:fs");
const registry=require("../src/registry.cjs");
const {build}=require("../src/catalog.cjs");
const fixture=require("../examples/tools/audit.json");
const root=join(__dirname,".."),file=join(root,"examples/tools/audit.json");
const run=(...args)=>spawnSync(process.execPath,[join(root,"bin/roamloop.cjs"),...args,"--catalog",file],
  {encoding:"utf8",timeout:6000,cwd:root});
const api=registry("tools",{});
const audit=(catalog,extra={})=>api.call("catalog_audit",{catalog,witnesses:true,...extra});
const tool=(name,properties={})=>({name,inputSchema:{type:"object"},...properties});
const list=(...names)=>({tools:names.map(n=>typeof n==="string"?tool(n):n)});

test("one offline command reads a JSON-RPC response and reproduces all three findings",async()=>{
  const original=fs.readFileSync(file);
  const cli=run("audit","--pretty");
  assert.equal(cli.status,0,cli.stderr);
  const report=JSON.parse(cli.stdout);
  assert.deepEqual(report,await audit(fixture));
  assert.equal(report.invoked,false);
  assert.equal(report.tools,4);
  assert.equal(report.definitionsRemoved,1);
  assert.equal(report.firstUnused.path,"/result/tools/3/inputSchema/$defs/Legacy");
  assert.equal(report.bytesSaved,27);
  assert.equal(report.beforeBytes-report.trimmedBytes,report.bytesSaved);
  const trimmed=JSON.parse(run("trim").stdout);
  assert.deepEqual(Object.keys(trimmed.result.tools[3].inputSchema.$defs),["Sheet"]);
  assert.equal(trimmed.result.tools[3].inputSchema.properties.limit.minimum,1);
  assert.equal((await audit(trimmed)).definitionsRemoved,0);
  const w=report.firstWitness;
  assert.equal(w.status,"found");
  assert.equal(w.id,"local:mcp:read_sheet");
  assert.equal(w.inputSchemaPath,"/result/tools/3/inputSchema");
  assert.equal(w.erase,"/properties/limit/minimum");
  assert.deepEqual(w.request,{limit:0});
  const valid=async(catalog,args)=>(await api.call("tool_trial",{catalog,tool:w.id,arguments:args})).input.valid;
  assert.equal(await valid(fixture,w.base),true);
  assert.equal(await valid(fixture,w.request),false);
  assert.equal(await valid(trimmed,w.request),false);
  const changed=structuredClone(fixture);
  delete changed.result.tools[3].inputSchema.properties.limit.minimum;
  assert.equal(await valid(changed,w.request),true);
  assert.deepEqual(fs.readFileSync(file),original);
});

test("a cutoff is checked against the route reader, including ties and catalog order",async()=>{
  const {siblingRisk:r}=await audit(fixture);
  assert.equal(r.readerTruncated,1);
  const [example]=r.examples;
  assert.equal(example.query,"read sheet");
  assert.equal(example.reader.rank,1);
  assert.equal(example.reader.position,4);
  assert.deepEqual(example.sharedSubject,["sheet"]);
  assert.equal(example.top[0].score,example.reader.score);
  assert.equal(example.deleteNamed.declaredReadOnly,false);
  assert.equal(example.deleteNamed.id,"local:mcp:delete_sheet");
  assert.equal(example.cutThroughTie,true);
  const route=registry("route",{catalog:build(fixture)});
  const visible=await route.call("lookup_tool",{task:example.query});
  const wide=await route.call("lookup_tool",{task:example.query,limit:4});
  assert.deepEqual(example.top.map(c=>c.id),visible.results.map(c=>c.id));
  assert.equal(wide.results[3].id,example.reader.id);
  assert.equal(visible.cutThroughTie,example.cutThroughTie);
  const reversed=structuredClone(fixture);
  reversed.result.tools.reverse();
  assert.equal((await audit(reversed)).siblingRisk.readerTruncated,0);
});

test("custom read query can bring the reader back and does not change the input evidence",async()=>{
  const query="read sheet structure";
  const result=run("audit","--query",query);
  assert.equal(result.status,0,result.stderr);
  const {siblingRisk:r,firstWitness}=JSON.parse(result.stdout);
  assert.equal(r.mode,"provided");
  assert.equal(r.readerTruncated,0);
  assert.equal(r.bothVisible,1);
  assert.equal(r.examples[0].reader.position,1);
  assert.deepEqual(firstWitness,(await audit(fixture)).firstWitness);
  const filtered=(await audit(fixture,{query:"read-only sheet"})).siblingRisk;
  assert.equal(filtered.readerTruncated,0);
  assert.equal(filtered.deleteNotShown,1);
  const missing=(await audit(fixture,{query:"volcano"})).siblingRisk;
  assert.equal(missing.readerNotRanked,1);
  assert.equal(missing.readerTruncated,0);
  for(const args of [["audit","--query"," "],["index","--query","sheet"],["audit","--query","a","--query","b"]]){
    const bad=run(...args);
    assert.equal(bad.status,2);assert.equal(bad.stdout,"");
  }
});

test("short lists, incomplete pages and unrelated names cannot demonstrate a top-three cut",async()=>{
  const short=(await audit(list("delete_sheet","get_sheet"))).siblingRisk;
  assert.equal(short.readerTruncated,0);
  assert.equal(short.shorterOnly,1);
  assert.equal(short.examples[0].reader.declaredReadOnly,null);
  const partial=structuredClone(fixture);
  partial.result.nextCursor="another-page";
  const report=await audit(partial);
  assert.equal(report.partial,true);
  assert.equal(report.siblingRisk.status,"partial_catalog");
  assert.equal(report.siblingRisk.queriesTested,0);
  const inputs=[
    list("get_invoice_by_id","delete_customer_by_id"),
    list("read_sheet","preview_delete_sheet"),
    list("read_sheet","get_delete_sheet"),
    list("read_sheet",tool("delete_sheet",{annotations:{readOnlyHint:true}})),
    list("delete_sheet",tool("read_sheet",{annotations:{readOnlyHint:false}})),
    list("delete_sheet",tool("read_sheet",{annotations:{destructiveHint:true}})),
    {servers:{red:list("read_sheet"),blue:list("delete_sheet")}},
    {commands:[{name:"read_sheet"},{name:"delete_sheet"}]}
  ];
  for(const input of inputs){
    const result=(await audit(input)).siblingRisk;
    assert.equal(result.status,"no_pairs");
    assert.deepEqual(result.examples,[]);
  }
});

test("a scored cutoff can also occur without a tie, using a shared subject in a description",async()=>{
  const catalog=list(tool("delete_image",{description:"Remove image from a sheet in the budget workbook."}),
    "copy_sheet_budget","move_sheet_budget","describe_sheet");
  const risk=(await audit(catalog,{query:"read budget workbook sheet"})).siblingRisk;
  assert.equal(risk.readerTruncated,1);
  assert.equal(risk.examples[0].cutThroughTie,false);
  assert.equal(risk.examples[0].reader.rank,4);
  assert.equal(risk.examples[0].deleteNamed.id,"local:mcp:delete_image");
});

test("a missing witness differs from an unsupported schema and skipped projections remain explicit",async()=>{
  const empty=await audit(list("simple"));
  assert.equal(empty.firstUnused,null);
  assert.equal(empty.firstWitness.status,"not_found");
  const opaque=tool("opaque",{inputSchema:{type:"object",$id:"urn:synthetic",$defs:{x:{type:"string"}}}});
  const blocked=await audit(list(opaque));
  assert.equal(blocked.firstWitness.status,"unavailable");
  assert.equal(blocked.firstWitness.unavailable,1);
  assert.equal(blocked.details[0].inputSupported,false);
  assert.equal(blocked.details[0].skip,"alternate_scope");
  assert.equal(blocked.firstUnused,null);
  const escaped=tool("typed",{inputSchema:{type:"object",$defs:{"a/b~":{type:"string"}},
    properties:{"q/~":{type:"integer",minimum:5}}}});
  const mixed=await audit({servers:{red:list(opaque),blue:list(escaped)}});
  assert.equal(mixed.firstWitness.status,"found");
  assert.equal(mixed.firstWitness.unavailable,1);
  assert.equal(mixed.firstWitness.erase,"/properties/q~1~0/minimum");
  assert.equal(mixed.firstUnused.path,"/servers/blue/tools/0/inputSchema/$defs/a~1b~0");
});

test("the report marks incomplete coverage when generated queries reach the bound",async()=>{
  const catalog=list(...Array.from({length:26},(_,i)=>["delete_topic"+i,"get_topic"+i]).flat());
  const {siblingRisk:r}=await audit(catalog);
  assert.equal(r.status,"incomplete");
  assert.equal(r.queriesTested,24);
  assert.equal(r.readersSkipped,2);
  assert.equal(r.shorterOnly,24);
  assert.equal(r.examples.length,6);
});
