#!/usr/bin/env node
import {parseArgs} from 'node:util'
import {passport} from './lib/passport.mjs'
import {xray} from './lib/xray.mjs'
import {json, need} from './lib/io.mjs'
import {language, help, showPassport, showXray, showVerify, diagnostic, safe} from './lib/locale.mjs'
import './check/engine.js'

function verify(args) {
  if (!args.length || args.length === 1 && args[0] === 'demo') {
    return RoamLoop.replay(json(new URL('./replay.json',import.meta.url)))
  }
  if (args[0] === 'check') args.shift()
  need(args.length === 1 || args.length === 2, 'Expected case.v1.json [results.json]')
  const report = RoamLoop.grade(...args.map(json))
  process.exitCode = {PASS:0, FAIL:1, UNKNOWN:3}[report.verdict]
  return report
}

const argv = process.argv.slice(2)
// Parsing can fail before we get values. Ignore literal rule text after "--".
const options = argv.slice(0,argv.indexOf('--') < 0 ? argv.length : argv.indexOf('--'))
const hint = options.findIndex(arg=>arg==='--lang' || arg.startsWith('--lang='))
let lang = language(hint < 0 ? undefined :
  options[hint]==='--lang' ? options[hint+1] : options[hint].slice(7)) || language()
try {
  const bool = {type:'boolean',multiple:false}
  const str = {type:'string'}
  const {values,positionals:[command,...args],tokens} = parseArgs({args:argv,allowPositionals:true,tokens:true,
    options:{json:bool,help:{...bool,short:'h'},version:{...bool,short:'v'},'dry-run':bool,ttl:str,hosts:str,lang:str}})
  const flags = tokens.filter(t=>t.kind === 'option').map(t=>t.name)
  need(new Set(flags).size === flags.length,'Repeated option')
  need(language(values.lang),'Use --lang en or --lang zh')
  lang = language(values.lang)
  if (values.help || !argv.length || command===undefined && flags.length===1 && values.lang) console.log(help(lang))
  else if (values.version) console.log(json(new URL('./package.json',import.meta.url)).version)
  else {
    need(command === 'passport' || flags.every(k=>k === 'json' || k === 'lang'),'Unsupported flag')
    const run = new Map([['passport',[passport,showPassport]],['xray',[xray,showXray]],['verify',[verify,showVerify]]])
    need(run.has(command),'Unknown command. Use roamloop --help')
    const [call,format] = run.get(command)
    const report = call(args,values)
    if (report.warnings?.length) process.exitCode = 3
    // Keep the original data contract, including X-Ray's existing JSON labels.
    console.log(values.json ? JSON.stringify(report) : format(report,lang).map(safe).join('\n'))
  }
} catch (error) {
  const machine = options.includes('--json')
  const msg = safe(diagnostic(error,machine ? 'en' : lang))
  console.error(machine ? JSON.stringify({error:msg}) : 'RoamLoop · '+msg)
  process.exitCode = 2
}
