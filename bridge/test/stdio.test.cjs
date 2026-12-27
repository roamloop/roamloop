"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const {spawnSync}=require("node:child_process");
const fs=require("node:fs"), os=require("node:os"),path=require("node:path");
const root=path.join(__dirname,".."), exe=path.join(root,"bin/roamloop.cjs");
const {modern,dispatch,old}=require("../src/stdio.cjs");
const {context}=require("../src/context.cjs");
const registry=require("../src/registry.cjs");
const info={name:"offline-tests",version:"1"};
const _meta={"io.modelcontextprotocol/protocolVersion":modern,
  "io.modelcontextprotocol/clientInfo":info,"io.modelcontextprotocol/clientCapabilities":{}};
const ask=(method,params={},id=2)=>({jsonrpc:"2.0",method,params,id});
const modernReq=(method,x={},id=1)=>ask(method,{_meta,...x},id);
const init=(version=old[0])=>ask("initialize",{protocolVersion:version,clientInfo:info,capabilities:{}},1);
function child(args,input=""){
  const r=spawnSync(process.execPath,[exe,...args],{input,encoding:"utf8",maxBuffer:4*1024*1024,timeout:25000});
  assert.ifError(r.error);return r;
}
function clean(args,input){
  const r=child(args,input);
  assert.equal(r.status,0,r.stderr);
  assert.equal(r.stderr,"");
  return JSON.parse(r.stdout);
}
test("CLI, today's discovery and legacy sessions expose the same demos",async()=>{
  const client=registry(null,await context());
  const queries=[modernReq("server/discover"),modernReq("tools/list"),init(),
    {jsonrpc:"2.0",method:"notifications/initialized"},ask("tools/list")];
  const expected=[];
  for(const name of client.keys){
    const spec=clean(["describe",name]);
    const base=clean(["call",name,"--demo"]);
    const args=name==="first_use"?{state:base.state}:spec.example;
    const actual=clean(["call",name],JSON.stringify(args));
    if(name!=="first_use")assert.deepEqual(actual,base);
    for(const wrap of [modernReq,ask]){
      queries.push(wrap("tools/call",{name,arguments:args},10+expected.length));
      expected.push({name,actual});
    }
  }
  const r=child(["mcp"],queries.map(q=>JSON.stringify(q)).join("\r\n")+"\n");
  assert.equal(r.status,0);
  assert.equal(r.stderr,"");
  const replies=r.stdout.trimEnd().split("\n").map(s=>JSON.parse(s));
  assert.equal(replies.length,expected.length+4);
  const [discovered,current,initialized,legacy,...calls]=replies;
  assert.ok(discovered.result.supportedVersions.includes(modern));
  assert.equal(initialized.result.protocolVersion,old[0]);
  assert.deepEqual(current.result.tools,legacy.result.tools);
  assert.deepEqual(current.result.tools,clean(["list"]).tools);
  assert.equal(current.result.cacheScope,"private");
  assert.equal(current.result.ttlMs,0);
  calls.forEach(({id,result},i)=>{
    assert.equal(id,10+i);assert.equal(result.isError,false);
    assert.deepEqual(result.structuredContent,expected[i].actual,expected[i].name);
    assert.deepEqual(JSON.parse(result.content[0].text),expected[i].actual);
  });
});
test("protocol versions, isolation, invalid ids and notifications",async()=>{
  for(const version of old){
    const run=dispatch(registry("body",await context()));
    assert.ok((await run(ask("tools/list"))).error);
    assert.equal((await run(init(version))).result.protocolVersion,version);
    assert.equal((await run(ask("tools/list"))).result.tools.length,3);
    assert.equal((await run(ask("ping",{},0))).id,0);
    assert.equal((await run(ask("missing"))).error.code,-32601);
    assert.equal((await run(ask("tools/call",{name:"human_task"}))).error.code,-32602);
    assert.equal((await run(ask("ping",{},null))).error.code,-32600);
    assert.equal(await run({jsonrpc:"2.0",method:"notifications/cancelled"}),undefined);
    assert.equal((await run(init())).error.code,-32600);
    assert.ok((await run(ask("server/discover"))).error);
    assert.ok((await run(ask("tools/list",{_meta:{..._meta,"io.modelcontextprotocol/protocolVersion":"unknown"}}))).error);
    assert.ok((await run(modernReq("tools/list",{cursor:"bad"}))).error);
  }
});
test("a long, broken, invalid or truncated message leaves the next call usable",()=>{
  const invalid=Buffer.from([0xff,10]);
  const packet=Buffer.concat([Buffer.from("{\n"+".".repeat(3*1024*1024)+"\n"),invalid,
    Buffer.from(JSON.stringify(modernReq("tools/list"))+"\n"+JSON.stringify(ask("ping")))]);
  const res=child(["mcp","--group","work"],packet);
  assert.equal(res.status,0);
  const rows=res.stdout.trim().split("\n").map(s=>JSON.parse(s));
  assert.deepEqual(rows.slice(0,3).map(x=>x.error.code),[-32700,-32600,-32700]);
  assert.equal(rows[3].result.tools.length,3);assert.ok(rows[4].result);
});
test("file inputs stay opt-in and cannot silently follow aliases or links",async t=>{
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),"local inputs "));
  t.after(()=>fs.rmSync(temp,{force:true,recursive:true}));
  const d=path.join(temp,"samples");
  fs.mkdirSync(d);
  fs.writeFileSync(path.join(d,"public.json"),'{"ok":true}');
  fs.writeFileSync(path.join(temp,"hidden.json"),"TEST_SECRET_SENTINEL");
  const plain=await context(), scoped=await context(d);
  assert.equal(JSON.parse(await scoped.readFile("public.json")).ok,true);
  await assert.rejects(plain.readFile("public.json"));
  for(const name of ["../hidden.json","./public.json",".env","/outside","C:\\outside","nested/.hidden","x\n", "x//b"]){
    await assert.rejects(scoped.readFile(name));
  }
  fs.linkSync(path.join(temp,"hidden.json"),path.join(d,"alias"));
  await assert.rejects(scoped.readFile("alias"));
  if(process.platform!=="win32"){
    fs.symlinkSync(path.join(temp,"hidden.json"),path.join(d,"linked"));
    await assert.rejects(scoped.readFile("linked"));
  }
  const r=child(["call","catalog_audit","--root",d,"--json",'{"file":"../hidden.json"}']);
  assert.equal(r.status,2);assert.equal(r.stdout,"");
  assert.ok(!r.stderr.includes(temp)&&!r.stderr.includes("TEST_SECRET_SENTINEL"));
});
test("invalid arguments, no credential requirements and --catalog bound across two MCP turns",()=>{
  for(const args of [["call","catalog_index","--demo","--json","{}"],["list","--group","all"],["mcp","--pretty"],["list","--input","x"],["unknown"]]){
    assert.equal(child(args).status,2);
  }
  const name="parcel_info";
  const messages=[modernReq("tools/list"),
    modernReq("tools/call",{name:"catalog_index",arguments:{}},2),
    modernReq("tools/call",{name:"lookup_tool",arguments:{tool:name}},3),
    modernReq("tools/call",{name:"tool_trial",arguments:{tool:name,arguments:{id:"X"}}},4)];
  const r=child(["mcp","--group","tools","--catalog",path.join(root,"examples/tools/parcels.json")],messages.map(q=>JSON.stringify(q)).join("\n")+"\n");
  const rows=r.stdout.trim().split("\n").map(q=>JSON.parse(q).result);
  assert.equal(rows[0].tools.length,6);
  assert.equal(rows[1].structuredContent.index.local[0],name);
  assert.equal(rows[2].structuredContent.results[0].tool.name,name);
  assert.equal(rows[3].structuredContent.input.valid,false);
  assert.equal(rows[3].structuredContent.sha256,rows[1].structuredContent.sha256);
});
test("repeated keys cannot mask a different input",()=>{
  for(const text of ['{"x":1,"x":2}','{"x":1,"\\u0078":2}', '{"event":{"x":"}","x":true}}']){
    const p=child(["call","body_trial","--json",text]);
    assert.equal(p.status,2);assert.ok(p.stderr.includes("unique keys"));
  }
  const q=child(["mcp"],'{"jsonrpc":"2.0","id":5,"method":"ping","id":3}\n');
  assert.equal(JSON.parse(q.stdout).error.code,-32700);
});
