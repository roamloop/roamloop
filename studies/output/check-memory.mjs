import assert from 'node:assert/strict'
import { mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

// Usage: node check-memory.mjs /path/to/built/server-memory/dist/index.js
const entry = process.argv[2] ?? join(import.meta.dirname, 'live/node_modules/mem224/dist/index.js')
const { KnowledgeGraphManager } = await import(pathToFileURL(resolve(entry)))
const dir = await mkdtemp(join(tmpdir(), 'cities-'))
try {
  const file = join(dir, 'cities.jsonl')
  const names = ['ΟΣΛΟ', 'ΒΟΛΟΣ']
  assert(names.every(name => name.includes('ΟΣ')))
  const lines = names.map(name => JSON.stringify({type:'entity', name, entityType:'city', observations:[]}))
  await writeFile(file, lines.join('\n') + '\n')
  const manager = new KnowledgeGraphManager(file)
  const actual = []
  for (const options of [{limit:1}, {}, {limit:2}]) {
    const { entities } = await manager.searchNodes('ΟΣ', options)
    actual.push(entities.map(e => e.name))
  }
  assert.deepEqual(actual, [['ΟΣΛΟ'], names, names])
  console.log('PASS  first match and both complete lists')
} finally {
  await rm(dir, {recursive:true, force:true})
}
