#!/usr/bin/env node
"use strict";
const {guard}=require("../src/validate.cjs");
const {context,readPipe,regular,json,problem,inputMax}=require("../src/context.cjs");
const registry=require("../src/registry.cjs");
const {version}=require("../package.json");
const help=`RoamLoop · local tools
  roamloop audit --catalog tools.json [--query "read sheet"] [--pretty]
  roamloop index|trim --catalog tools.json
  roamloop lookup "TASK" --catalog tools.json
  roamloop check NAME --catalog tools.json --json '{"id":"03"}'
  roamloop list [--group tools|route|work|body|people]
  roamloop mcp --group route --catalog tools.json
  roamloop describe TOOL
  roamloop call TOOL [--demo | --json '{}' | --input sample.json] [--root examples]
  roamloop mcp [--group work] [--root examples] [--catalog tools.json]

Audit a saved MCP tools/list response offline. See unused $defs, one-rule examples
and read/delete names around the top-three cutoff. Nothing in the catalog is run.
  roamloop audit --catalog examples/tools/audit.json --pretty

Pass a single JSON object via stdin when no input flag is given. Use --pretty for display.
File access in tool arguments is off unless --root points to a dedicated input folder.
Use "call verify_xlsx_edit --demo" to check the effect of a frozen formula.
`;
async function main(argv) {
  const [command,...tail]=argv;
  if(!command||command==="--help"||command==="-h"||command==="help"){process.stdout.write(help);return}
  if(command==="--version"){process.stdout.write(version+"\n");return}
  const flags=Object.create(null),args=[];
  for(let i=0;i<tail.length;i++){
    let part=tail[i];
    if(!part.startsWith("--")){args.push(part);continue}
    let key=part.slice(2);
    guard(["demo","json","input","root","group","pretty","catalog","query"].includes(key)&&!(key in flags),"Unknown or repeated option. See --help.");
    if(["demo","pretty"].includes(key)){flags[key]=true;continue}
    guard(tail[i+1]&&!tail[i+1].startsWith("--"),"Missing option value.");
    flags[key]=tail[++i];
  }
  const fast=["index","audit","trim","lookup","check"].includes(command);
  guard(!("query" in flags)||command==="audit"&&!!flags.query.trim(),"Use --query with a read task for audit.");
  guard(fast||["call","list","describe","mcp"].includes(command),"Unknown command. See --help.");
  guard(args.length===(["call","describe","lookup","check"].includes(command)?1:0),"Wrong arguments. See --help.");
  const count=["input","json","demo"].filter(k=>k in flags).length;
  guard(count<2&&(!count||command==="call"||command==="check"&&!flags.demo),"Supply only one input to a call.");
  guard(!flags.pretty||command!=="mcp","Pretty printing is unavailable on stdio.");
  guard(!flags.root||["call","mcp"].includes(command),"Use --root with call or mcp.");
  const ctx=await context(flags.root);
  if(flags.catalog){
    guard(!flags.demo&&(["call","mcp"].includes(command)||fast),"Use --catalog with a catalog operation.");
    ctx.catalog=require("../src/catalog.cjs").build(await regular(flags.catalog,1048576));
  }
  if(flags.group==="route"&&["mcp","call"].includes(command)){
    guard(ctx.catalog,"Route mode needs --catalog with a local manifest.");
    guard(!flags.root,"Route mode uses only its startup catalog.");
  }
  const api=registry(flags.group,ctx);
  let result;
  if(fast){
    guard(ctx.catalog,"Provide --catalog with a local JSON or YAML file.");
    guard(!flags.group||flags.group==="tools","Select --group tools for catalog commands.");
    if(command==="index") result=ctx.catalog.index;
    if(command==="audit") result=await api.call("catalog_audit",{witnesses:true,...(flags.query?{query:flags.query}:{})});
    if(command==="trim"){
      const clone=structuredClone(ctx.catalog.data);
      const view=require("../src/catalog.cjs").build(clone);
      for(const row of view.rows)if(row.projection.removed.length&&Object.hasOwn(row.raw,"inputSchema")){
        row.raw.inputSchema=row.projection.after.inputSchema;
      }
      result=clone;
    }
    if(command==="lookup"){
      const s=args[0];
      result=await api.call("lookup_tool",ctx.catalog.byId.has(s)||ctx.catalog.names.has(s)||ctx.catalog.rows.some(t=>t.entry.route===s)?{tool:s}:{task:s});
    }
    if(command==="check"){
      guard(count||!process.stdin.isTTY,"Pipe JSON arguments or use --json.");
      const input=flags.input?json(await regular(flags.input,inputMax)):flags.json?json(flags.json):await readPipe(process.stdin);
      result=await api.call("tool_trial",{tool:args[0],arguments:input,witnesses:true});
    }
  }
  if(command==="list")result=api.list();
  if(command==="describe")result=api.details(args[0]);
  if(command==="call"){
    const t=api.details(args[0]);
    guard(count||!process.stdin.isTTY,"Pipe in JSON, or use --demo.");
    const request=flags.demo?structuredClone(t.example):
      flags.input?json(await regular(flags.input,inputMax)):
      flags.json?json(flags.json):await readPipe(process.stdin);
    result=await api.call(t.name,request);
  }
  if(command==="mcp")return require("../src/stdio.cjs").serve(api);
  process.stdout.write(JSON.stringify(result,null,flags.pretty?2:0)+"\n");
}
main(process.argv.slice(2)).catch(err=>{
  process.stderr.write(JSON.stringify({error:problem(err)})+"\n");
  process.exitCode=2;
});
