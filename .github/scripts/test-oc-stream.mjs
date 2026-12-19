import { strict as assert } from 'node:assert'
import { mkdtempSync, readFileSync, existsSync, rmSync } from 'node:fs'
import os from 'node:os'
import { join } from 'node:path'
import { spawnSync } from 'node:child_process'

const root = mkdtempSync(join(os.tmpdir(), 'oc-stream-'))
const event = (type, extras={}, sessionID='ses_root') => ({type,sessionID,part:{messageID:'m',...extras}})
const start = event('step_start')
const progress = event('text',{text:'OC-STATUS: waiting for tests'})
const stop = event('step_finish',{reason:'stop'})
const answer = event('text',{text:'OC-DONE: tested'})
const run = (events,code=0) => {
  const file = join(root,'answer')
  rmSync(file,{force:true})
  const res = spawnSync(process.execPath,['.github/scripts/oc-stream.mjs',join(root,'id'),file,'1',''],{
    encoding:'utf8',input:events.map(x=>JSON.stringify(x)).join('\n')
  })
  assert.equal(res.status,code,res.stderr)
  return existsSync(file) ? readFileSync(file,'utf8').trim() : ''
}
try {
  assert.equal(run([start,progress,stop]),'')
  assert.equal(run([start,progress,event('text',{text:'OC-BLOCKED: dependency'}),stop]),'OC-BLOCKED: dependency')
  assert.equal(run([start,answer]),'')
  assert.equal(run([start,answer,event('step_finish',{reason:'tool-calls'})]),'')
  assert.equal(run([start,answer,stop,event('error')],1),'')
  assert.equal(run([start,progress,event('text',{text:'child'},'ses_child'),stop]),'')
  assert.equal(run([start,progress,answer,stop]),'OC-DONE: tested')
  assert.equal(run([start,event('text',{text:'first'}),event('text',{text:'second'}),stop]),'first\n\nsecond')
  console.log('Only complete root answers survive terminal validation: OK')
} finally {
  rmSync(root,{force:true,recursive:true})
}
