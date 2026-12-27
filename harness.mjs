import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import path from 'node:path'
import os from 'node:os'
import fs from 'node:fs'
import assert from 'node:assert/strict'

export const pkg = fileURLToPath(new URL('./',import.meta.url))
export const sample = name=>path.join(pkg,'examples',name+'.json')
export function sandbox(t) {
  const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'RoamLoop test '))
  t.after(()=>fs.rmSync(cwd,{recursive:true,force:true}))
  const file = name=>path.join(cwd,name)
  function write(name,value) {
    fs.mkdirSync(path.dirname(file(name)),{recursive:true})
    fs.writeFileSync(file(name),typeof value === 'string'?value:JSON.stringify(value))
  }
  const read = name=>fs.readFileSync(file(name),'utf8')
  function run(args,code=0) {
    const result=spawnSync(process.execPath,[path.join(pkg,'cli.mjs'),...args],{cwd,encoding:'utf8',timeout:10000})
    assert.equal(result.status,code,JSON.stringify({args,...result}))
    return result.stdout || result.stderr
  }
  const json=(args,code)=>JSON.parse(run([...args,'--json'],code))
  return {cwd,file,write,read,run,json,passport:(args=[],code)=>json(['passport',...args],code)}
}
