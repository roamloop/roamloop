import fs from 'node:fs'
import path from 'node:path'
import { randomUUID } from 'node:crypto'

export function need(ok, message = 'Invalid input') {
  if (!ok) throw new Error(message)
}
export const plain = value => value !== null && typeof value === 'object' && !Array.isArray(value)
export const encode = value => JSON.stringify(value, null, 2) + '\n'
export const limit = 1024 * 1024

export function read(file, optional = false) {
  const stat = fs.lstatSync(file, { throwIfNoEntry: false })
  if (!stat && optional) return null
  need(stat?.isFile() && stat.size <= limit, `Expected regular file ≤1 MiB: ${file}`)
  const bytes = fs.readFileSync(file)
  need(bytes.length <= limit && !bytes.includes(0), `Invalid text: ${file}`)
  return new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes)
}
export function parse(text, file) {
  try { return JSON.parse(text.replace(/^\uFEFF/, '')) }
  catch { throw new Error(`Invalid JSON: ${file}`) }
}
export const json = file => parse(read(file), file)

// Only called with fixed, project-relative paths owned by the adapter.
export function parents(file, create = false) {
  let current = '.'
  for (const part of path.dirname(file).split(path.sep)) {
    current = path.join(current, part)
    let stat = fs.lstatSync(current, { throwIfNoEntry: false })
    if (!stat && create) {
      fs.mkdirSync(current, { mode: 0o700 })
      stat = fs.lstatSync(current)
    }
    if (!stat) return
    need(stat.isDirectory(), `Refusing non-directory or symlink: ${current}`)
  }
}

export function snapshot(file) {
  parents(file)
  return read(file, true)
}

function replace({file, before, after, mode}) {
  parents(file, true)
  need(snapshot(file) === before, `Concurrent edit: ${file}`)
  if (after === null) return fs.unlinkSync(file)
  const tmp = file + '.' + randomUUID() + '.tmp'
  const fd = fs.openSync(tmp, 'wx', 0o600)
  try {
    try {
      fs.writeFileSync(fd, after)
      fs.fchmodSync(fd, mode)
      fs.fsyncSync(fd)
    } finally { fs.closeSync(fd) }
    need(snapshot(file) === before, `Concurrent edit: ${file}`)
    fs.renameSync(tmp, file)
  } finally { fs.rmSync(tmp, {force:true}) }
}

export function commit(changes) {
  const pending = changes.filter(c => c.before !== c.after)
  for (const c of pending) {
    need(c.after === null || Buffer.byteLength(c.after) <= limit, `Output too large: ${c.file}`)
    need(snapshot(c.file) === c.before, `Concurrent edit: ${c.file}`)
    c.mode = c.before === null ? 0o600 : fs.lstatSync(c.file).mode & 0o777
  }
  const done = []
  try {
    for (const change of pending) {
      replace(change)
      done.push(change)
    }
  } catch (error) {
    const failed = []
    for (const c of done.reverse()) {
      try { replace({...c, before:c.after, after:c.before}) }
      catch { failed.push(c.file) }
    }
    if (failed.length) throw new Error(`${error.message}. Inspect partial rollback: ${failed.join(', ')}`)
    throw error
  }
}
