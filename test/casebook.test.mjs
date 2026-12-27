import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import '../check/engine.js'
import '../check/samples.js'
const load=name=>JSON.parse(readFileSync(new URL('../examples/'+name,import.meta.url)))
for (const [id,d] of Object.entries(RoamSamples)) {
  test(id+' uses the same files in the browser and the CLI',()=>{
    assert.deepEqual(d.suite,load(d.fileCase))
    for (const [file,k,status] of [[d.fileBefore,'before','FAIL'],[d.fileAfter,'after','PASS']]) {
      assert.deepEqual(d[k],load(file))
      const r=RoamLoop.grade(d.suite,d[k])
      assert.equal(r.verdict,status)
      assert.deepEqual(r.rows[0].checks.map(x=>x.verdict),['PASS','PASS',status])
    }
    assert.equal(RoamLoop.grade(d.suite).verdict,'UNKNOWN')
  })
}
