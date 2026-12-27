"use strict";
// Extracted from A07/board.js. No DOM or evaluators.
const t=(_zh,en)=>en,check=(yes,message)=>{if(!yes)throw Error(message)};
  // A10's exported catalogs store normalized tools of all three kinds together.
  const isCatalog=doc=>["capability-catalog/1"].includes(doc?.schema);
  function readEntries(doc){
    if(!isCatalog(doc))return globalThis.CapabilityDesk.importCatalog(doc);
    check(Array.isArray(doc.tools) && doc.tools.length,t("目录需要非空的 tools 数组。","The catalog needs a nonempty tools array."));
    return globalThis.CapabilityDeskCatalog.normalized(doc.tools);
  }
  // Edit the actual source field, never a normalized title or OpenAPI route.
  const pointerPart=k=>String(k).replaceAll("~","~0").replaceAll("/","~1");
  function sourceField(doc,tool,index) {
    if(isCatalog(doc))return {path:"/tools/"+index,entry:doc.tools[index]};
    if(tool.kind==="cli")return {path:"/commands/"+index,entry:doc.commands[index]};
    if(tool.kind==="mcp")return {path:(doc.result?"/result":"")+"/tools/"+index,entry:(doc.result??doc).tools[index]};
    const [verb,...rest]=tool.route.split(" ");
    const route=rest.join(" ");
    let entry=doc.paths[route], path="/paths/"+pointerPart(route);
    while(entry.$ref) {
      path=entry.$ref.slice(1);
      entry=path.slice(1).split("/").reduce((p,k)=>p[k.replaceAll("~1","/").replaceAll("~0","~")],doc);
    }
    return {path:path+"/"+verb.toLowerCase(),entry:entry[verb.toLowerCase()]};
  }
  const patchOps=(path,oldValue,newValue)=>[{op:"test",path,value:oldValue},{op:"replace",path,value:newValue}];
module.exports={isCatalog,readEntries,sourceField,patchOps};
