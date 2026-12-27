"use strict";
const fs=require("node:fs");
const fsp=fs.promises;
const path=require("node:path");
const {guard,InputError}=require("./validate.cjs");
const {readJSON}=require("./engine.cjs")("B01","base.js");
const inputMax=2*1024*1024;
const outputMax=2*1024*1024;
const fileMax=8*1024*1024;
const decoder=new TextDecoder("utf-8",{fatal:true});
function json(raw){
  const b=Buffer.isBuffer(raw)?raw:Buffer.from(raw);
  guard(b.length>0&&b.length<=inputMax,"Expected up to 2 MiB of UTF-8 JSON.");
  try{return readJSON(decoder.decode(b))}
  catch{throw new InputError("Expected UTF-8 JSON with unique keys.")}
}
async function regular(target,n){
  const handle=await fsp.open(target,fs.constants.O_RDONLY|(fs.constants.O_NOFOLLOW||0)|(fs.constants.O_NONBLOCK||0));
  try{
    const st=await handle.stat();
    guard(st.isFile()&&st.size<=n&&st.nlink===1,"Provide a plain file within the size limit.");
    const buffer=Buffer.alloc(st.size+1);
    let cursor=0;
    while(cursor<buffer.length){
      const {bytesRead}=await handle.read(buffer,cursor,buffer.length-cursor,cursor);
      if(!bytesRead)break;
      cursor+=bytesRead;
    }
    guard(cursor===st.size,"File changed during read. Retry with a copy.");
    return buffer.subarray(0,cursor);
  }finally{await handle.close()}
}
async function context(root){
  const home=root?await fsp.realpath(path.resolve(root)):null;
  if(home)guard((await fsp.stat(home)).isDirectory(),"--root must point to a directory.");
  return {async readFile(rel,max=inputMax){
    guard(home,"A local file needs an explicit --root directory.");
    guard(typeof rel==="string"&&rel&&rel.length<=512&&!path.isAbsolute(rel)&&
      !/[\\:\x00-\x1f]/.test(rel)&&!rel.split("/").some(k=>!k||k.startsWith(".")),
      "Supply an ordinary relative file name under --root.");
    guard(Number.isSafeInteger(max)&&max>0&&max<=fileMax,"File size limit exceeded.");
    let current=home;
    try {
      for(const component of rel.split("/")){
        current=path.join(current,component);
        const status=await fsp.lstat(current);
        guard(!status.isSymbolicLink(),"Links are not accepted. Copy the input into --root.");
      }
      guard(await fsp.realpath(current)===current,"Expected a regular file under --root.");
      return await regular(current,max);
    }catch(err){
      if(err instanceof InputError)throw err;
      throw new InputError("Cannot open this file under --root.");
    }
  }};
}
async function readPipe(stream){
  let n=0;const chunks=[];
  for await(const chunk of stream){
    n+=chunk.length;
    guard(n<=inputMax,"Input exceeds 2 MiB.");
    chunks.push(chunk);
  }
  return json(Buffer.concat(chunks));
}
function problem(err){
  return err instanceof InputError ? String(err.message).slice(0,250) :
    "The local tool could not complete the request. Check its example and input format.";
}
module.exports={readJSON,inputMax,outputMax,fileMax,context,regular,readPipe,json,problem};
