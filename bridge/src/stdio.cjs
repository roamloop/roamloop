"use strict";
const {once}=require("node:events");
const {dict,InputError}=require("./validate.cjs");
const {inputMax,problem,readJSON}=require("./context.cjs");
const metadata=require("../package.json");
const modern="2026-07-28", old=["2025-11-25","2025-06-18","2025-03-26","2024-11-05"];
const key="io.modelcontextprotocol/";
const identity={name:"roamloop",version:metadata.version},capabilities={tools:{}};
const description="Read-only local checks. A simulation never dispatches a device or contacts a person.";
const replyError=(id,code,message,data)=>({jsonrpc:"2.0",id,error:{code,message,...(data?{data}:{})}});
const has=(o,k)=>o!=null&&Object.hasOwn(o,k);
function dispatch(api){
  let legacy=null;
  return async msg=>{
    if(!dict(msg)||msg.jsonrpc!=="2.0")return replyError(null,-32600,"Invalid request");
    // This server never originates requests.
    if(!has(msg,"method")&&(has(msg,"result")||has(msg,"error")))return;
    if(typeof msg.method!=="string")return replyError(null,-32600,"Expected method");
    if(!has(msg,"id"))return;
    if(!Number.isSafeInteger(msg.id)&&typeof msg.id!=="string")return replyError(null,-32600,"Invalid request id");
    const {id,method,params:p={}}=msg;
    const error=(code,text,data)=>replyError(id,code,text,data);
    if(!dict(p)||(has(p,"_meta")&&!dict(p._meta)))return error(-32602,"Expected named params");
    const m=p._meta??{};
    const version=m[key+"protocolVersion"];
    const current=version!==undefined||method==="server/discover";
    const result=o=>({jsonrpc:"2.0",id,result:current?
      {...o,resultType:"complete",_meta:{[key+"serverInfo"]:identity}}:o});
    if(current){
      if(typeof version!=="string"||!dict(m[key+"clientCapabilities"]))
        return error(-32602,"Supply protocolVersion and clientCapabilities in params._meta");
      if(version!==modern)return error(-32022,"Unsupported protocol version",{supported:[modern,...old],requested:version});
      if(method==="server/discover")return result({supportedVersions:[modern,...old],capabilities,instructions:description});
    }else if(method==="initialize"){
      if(legacy!==null)return error(-32600,"Already initialized");
      if(typeof p.protocolVersion!=="string"||!dict(p.capabilities)||!dict(p.clientInfo)||
        typeof p.clientInfo.name!=="string"||typeof p.clientInfo.version!=="string")return error(-32602,"Invalid initialization parameters");
      legacy=old.includes(p.protocolVersion)?p.protocolVersion:old[0];
      return result({protocolVersion:legacy,capabilities,serverInfo:identity,instructions:description});
    }
    if(method==="ping")return result({});
    if(!current&&!legacy)return error(-32602,"Initialize first or provide modern request metadata");
    if(method==="tools/list"){
      if(p.cursor!=null)return error(-32602,"No additional page");
      return result(current?{...api.list(),cacheScope:"private",ttlMs:0}:api.list());
    }
    if(method!=="tools/call")return error(-32601,"Method not found");
    if(typeof p.name!=="string"||!api.has(p.name))return error(-32602,"Unknown tool");
    if(has(p,"arguments")&&!dict(p.arguments))return error(-32602,"Expected an arguments object");
    try {
      const value=await api.call(p.name,p.arguments??{});
      const text=JSON.stringify(value);
      const structured=current||legacy==="2025-11-25"||legacy==="2025-06-18";
      const concise=structured&&Buffer.byteLength(text)>32768;
      const content=[{type:"text",text:concise?"Read the complete result in structuredContent.":text}];
      return result({...structured?{structuredContent:value}:{},content,isError:false});
    }catch(err){
      const note=problem(err);
      if(err instanceof InputError&&(err.message.startsWith("arguments ")||err.message.startsWith("arguments.")))
        return error(-32602,note);
      return result({isError:true,content:[{type:"text",text:note}]});
    }
  };
}
// Keep at most one bounded line in memory, even if the sender omits LF.
async function serve(api,input=process.stdin,output=process.stdout){
  const processOne=dispatch(api);
  const decoder=new TextDecoder("utf8",{fatal:true});
  const send=async msg=>{if(msg&&!output.write(JSON.stringify(msg)+"\n"))await once(output,"drain")};
  let chunks=[],bytes=0,tooLong=false;
  const append=b=>{
    bytes+=b.length;
    if(bytes>inputMax+16384){chunks=[];tooLong=true}
    if(!tooLong&&b.length)chunks.push(b);
  };
  const finish=async()=>{
    if(tooLong)await send(replyError(null,-32600,"Request exceeds the local limit"));
    else if(bytes){
      let msg;
      try{msg=readJSON(decoder.decode(Buffer.concat(chunks)))}
      catch{await send(replyError(null,-32700,"Parse error"))}
      if(msg!==undefined){
        try{await send(await processOne(msg))}
        catch{if(dict(msg)&&has(msg,"id"))await send(replyError(msg.id,-32603,"Local processing error"))}
      }
    }
    chunks=[];bytes=0;tooLong=false;
  };
  for await(const block of input){
    const raw=Buffer.from(block);
    let start=0,next;
    while((next=raw.indexOf(10,start))!==-1){
      append(raw.subarray(start,next));await finish();start=next+1;
    }
    append(raw.subarray(start));
  }
  if(bytes)await finish();
}
module.exports={serve,dispatch,modern,old};
