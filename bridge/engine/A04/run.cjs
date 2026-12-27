'use strict';
require('./formula.js');
require('./book.js');
require('./check.js');
const fs=require('node:fs');
try{
  const {files,rule,options,edits}=JSON.parse(fs.readFileSync(0,'utf8'));
  const old=Book.decode(files[0]);
  if(edits){
    if(!Array.isArray(edits)||!edits.length)throw Error('请提供至少一项更改。');
    const changes=Object.create(null);
    for(const {address,value} of edits){
      const c=old.cells.get(address);
      if(!c||c.f||!Number.isFinite(c.v)||!Number.isFinite(value)||Object.hasOwn(changes,address))
        throw Error('只接受现有数字源格和有限数值，同一地址只写一次。');
      changes[address]=value;
    }
    const next=Formulas.recalc(old,changes);
    if(next.unknown.size)throw Error('存在不支持的公式，无法安全更新缓存。');
    const editsByFile=Object.create(null);
    for(const [key,c] of old.cells){
      const val=next.get(key);
      if(!Object.hasOwn(changes,key)&&(!c.f||val===c.v||(val===''&&c.v==null)))continue;
      if(!Number.isFinite(val))throw Error('只支持数值型结果的更改。');
      (editsByFile[old.sheets.get(c.sheet).path]??={})[c.ref]=val;
    }
    process.stdout.write(JSON.stringify(editsByFile));
  }else{
    const now=Book.decode(files[1]);
    const data=Check.compare(old,now,Check.ruleFrom(...rule),options);
    process.stdout.write(JSON.stringify({data,text:Check.report(data)}));
  }
}catch(e){console.error(e.message);process.exitCode=2;}
