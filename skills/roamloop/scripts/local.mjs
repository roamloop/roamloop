// SPDX-License-Identifier: Apache-2.0
// Deliberately read only local JSON files. Never load an MCP catalog or execute a proposed tool.
import {readFileSync, lstatSync} from 'node:fs'
export const requireOK = condition => { if(!condition) throw new Error('invalid') }

// JSON.parse keeps the last duplicate member. Check keys on the original valid input
// too, so that two different "calls" or "items" declarations never silently win.
function uniqueMembers(text) {
  const scopes=[]
  const tokens=/"(?:[^"\\]|\\.)*"|[{}\[\]:]/g
  let prev
  for(const [token] of text.matchAll(tokens)){
    if(token==='{' || token==='['){
      requireOK(scopes.length<32)
      scopes.push(token==='{' ? new Set() : null)
    } else if(token==='}' || token===']') scopes.pop()
    else if(token===':'){
      const label=JSON.parse(prev)
      const keys=scopes.at(-1)
      requireOK(keys && !keys.has(label))
      keys.add(label)
    }
    prev=token
  }
}
export function load(file){
  const st=lstatSync(file)
  requireOK(st.isFile() && st.size<=1048576)
  const bytes=readFileSync(file)
  requireOK(bytes.length<=1048576)
  const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes)
  const value=JSON.parse(text)
  uniqueMembers(text)
  return value
}
