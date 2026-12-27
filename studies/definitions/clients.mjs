// Place in the npm study environment to resolve the pinned SDK.
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { execFileSync } from 'node:child_process';
import { resolve, dirname } from 'node:path';
import { readFileSync, realpathSync } from 'node:fs';
import assert from 'node:assert/strict';
const entry=resolve(process.argv[2]);
const cli=(...args)=>JSON.parse(execFileSync(entry,args,{timeout:30000}));
const client=new Client({name:'local-interop',version:'1.0'});
const transport=new StdioClientTransport({command:entry,args:['mcp'],stderr:'pipe'});
let mainResult;
try {
  await client.connect(transport);
  const {tools}=await client.listTools();
  assert.deepEqual(tools.map(t=>t.name),cli('list').tools.map(t=>t.name));
  for(const {name} of tools){
    const args=name==='first_use'?{state:cli('call',name,'--demo').state}:cli('describe',name).example;
    const r=await client.callTool({name,arguments:args});
    assert.equal(r.isError,false);
    assert.deepEqual(r.structuredContent,cli('call',name,'--json',JSON.stringify(args)));
  }
  mainResult={client:'@modelcontextprotocol/sdk',server:client.getServerVersion(),checked:tools.length};
}finally{await client.close()}

const file=resolve(dirname(realpathSync(entry)),'../examples/tools/parcels.json');
const route=new Client({name:'local-route',version:'1.0'});
const sub=new StdioClientTransport({
  command:entry,args:['mcp','--group','route','--catalog',file],stderr:'pipe'
});
try {
  await route.connect(sub);
  assert.deepEqual((await route.listTools()).tools.map(x=>x.name),['lookup_tool','tool_trial']);
  async function call(name,args){
    const reply=await route.callTool({name,arguments:args});
    assert.equal(reply.isError,false);
    return reply.structuredContent;
  }
  const idx=await call('lookup_tool',{});
  assert.equal(idx.index.local.length,3);
  const found=await call('lookup_tool',{task:'parcel',limit:1});
  assert.equal(found.leaders,2);
  assert.equal(found.cutThroughTie,true);
  const [tool]=(await call('lookup_tool',{tool:'parcel_info'})).results;
  assert.deepEqual(tool.inputSchema,JSON.parse(readFileSync(file,'utf8')).tools[0].inputSchema);
  const good={id:'12',unit:'g'};
  for(const [args,ok] of [[{id:'1'},false],[good,true]]){
    const answer=await call('tool_trial',{tool:tool.id,arguments:args});
    assert.equal(answer.invoked,false);
    assert.equal(answer.input.valid,ok);
    assert.deepEqual(answer.request,ok?{method:'tools/call',params:{name:'parcel_info',arguments:good}}:null);
  }
  console.log(JSON.stringify({...mainResult,route_calls:5}));
}finally{await route.close()}
