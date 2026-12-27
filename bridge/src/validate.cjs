"use strict";
// Validate a small, closed subset used by the adapters. Imported definitions are data.
const dict=x=>x!==null && typeof x==="object" && !Array.isArray(x);
const reserved=new Set(["__proto__","constructor","prototype"]);
const owned=(x,k)=>x!=null&&Object.hasOwn(x,k);
class InputError extends Error {
  constructor(message){super(message);this.name="InputError"}
}
function guard(ok,message){if(!ok)throw new InputError(message)}
function shape(value){
  let count=0;
  function visit(v,d) {
    guard(d<=56&&++count<=135000,"Input is too large or too deeply nested.");
    if(typeof v==="number")guard(Number.isFinite(v)&&(!Number.isInteger(v)||Number.isSafeInteger(v)),"Use strings for large integers.");
    if(Array.isArray(v))for(const item of v)visit(item,d+1);
    else if(dict(v)){
      guard([null,Object.prototype].includes(Object.getPrototypeOf(v)),"Expected JSON objects.");
      for(const k of Object.keys(v)){
        guard(!reserved.has(k),"Reserved field in input.");
        visit(v[k],d+1);
      }
    }
  }
  visit(value,0);
  return value;
}
function validate(schema,args) {
  shape(args);
  function check(s,v,p) {
    const fail=reason=>{throw new InputError(p+" "+reason)};
    if(s===false)fail("is not allowed.");
    if(s===true)return;
    guard(dict(s),"Invalid built-in argument schema.");
    if(s.type){
      const t=Array.isArray(v)?"array":v===null?"null":typeof v;
      if(![s.type].flat().some(k=>k===t||k==="integer"&&Number.isSafeInteger(v)))fail("must be "+[s.type].flat().join(" or ")+".");
    }
    if(s.enum&&!s.enum.includes(v))fail("must be one of the declared options.");
    if(owned(s,"const")&&s.const!==v)fail("must match its declared value.");
    if(typeof v==="number"&&(v<s.minimum||v>s.maximum||v<=s.exclusiveMinimum||v>=s.exclusiveMaximum))fail("is outside its allowed range.");
    if(typeof v==="string"){
      const n=Array.from(v).length;
      if(n<s.minLength||n>s.maxLength)fail("has an invalid length.");
      if(s.pattern&&!new RegExp(s.pattern,'u').test(v))fail("has an invalid format.");
    }
    if(Array.isArray(v)){
      if(v.length<s.minItems||v.length>s.maxItems)fail("has the wrong number of items.");
      if(s.uniqueItems&&new Set(v.map(x=>JSON.stringify(x))).size!==v.length)fail("has duplicate items.");
      if(owned(s,"items"))v.forEach((x,i)=>check(s.items,x,p+"["+i+"]"));
    }else if(dict(v)){
      for(const k of s.required??[])if(!owned(v,k))fail("needs "+k+".");
      for(const k of Object.keys(v)){
        if(owned(s.properties,k))check(s.properties[k],v[k],p+"."+k);
        else if(s.additionalProperties===false)fail("contains an unknown field.");
        else if(dict(s.additionalProperties))check(s.additionalProperties,v[k],p+".*");
      }
    }
  }
  check(schema,args,"arguments");
  return args;
}
module.exports={guard,dict,shape,validate,InputError};
