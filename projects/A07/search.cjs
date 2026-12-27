/* One import and one call per catalog & request. No network service or arbitrary plugin loading. */
'use strict'
const fs=require('node:fs'),engine=require('../A10/engine.js')
const {docs,queries}=JSON.parse(fs.readFileSync(0,'utf-8'))
const catalog=docs.flatMap(d=>engine.importCatalog(d,'bench'))
const queriesById={}
for(const q of queries){
 const mod=catalog.map(o=>o.name===q.change.name?{...o,description:o.description.replace(q.change.old,()=>q.change.new)}:o)
 const one=row=>engine.search(q.ask,q.constraints,row).candidates.slice(0,2).map(t=>t.name)
 queriesById[q.id]={before:one(catalog),after:one(mod)}
}
process.stdout.write(JSON.stringify({catalog,found:queriesById}))
