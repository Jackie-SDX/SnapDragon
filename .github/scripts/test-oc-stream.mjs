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
let log
const run = (events,code=0) => {
  const file = join(root,'answer')
  rmSync(file,{force:true})
  const res = spawnSync(process.execPath,['.github/scripts/oc-stream.mjs',join(root,'id'),file,'1',''],{
    encoding:'utf8',input:events.map(x=>JSON.stringify(x)).join('\n')
  })
  assert.equal(res.status,code,res.stderr)
  log = res.stdout
  return existsSync(file) ? readFileSync(file,'utf8').trim() : ''
}
try {
  const error = {type:'provider.transport',message:'Timed out waiting for response headers'}
  const retry = {...event('retry'),attempt:2,nextRetryAt:Date.now()+2100,error}
  assert.equal(run([start,retry,{...event('error'),error}],1),'')
  assert.match(log,/Provider retry 2 .*response header timeout/)
  assert.doesNotMatch(log,/first model event/)
  assert.equal(readFileSync(join(root,'answer.failure'),'utf8'),'provider_no_response')
  const gateway = {...event('error'),error:{status:504,message:'Gateway timeout'}}
  assert.equal(run([start,gateway],1),'')
  assert.equal(readFileSync(join(root,'answer.failure'),'utf8'),'gateway_no_response')
  assert.equal(run([start,progress,gateway],1),'')
  assert.equal(readFileSync(join(root,'answer.failure'),'utf8'),'gateway_timeout')
  assert.equal(run([start,progress,{...event('error'),error}],1),'')
  assert.equal(readFileSync(join(root,'answer.failure'),'utf8'),'provider_header_timeout')
  assert.equal(run([start,retry,answer,stop]),'OC-DONE: tested')
  assert.match(log,/first model event/)
  assert.equal(run([start,progress,stop]),'')
  assert.equal(run([start,answer]),'')
  assert.equal(run([start,answer,event('step_finish',{reason:'tool-calls'})]),'')
  assert.equal(run([start,answer,stop,event('error')],1),'')
  assert.equal(run([start,progress,event('text',{text:'child'},'ses_child'),stop]),'')
  assert.equal(run([start,progress,answer,stop]),'OC-DONE: tested')
  assert.equal(run([start,event('text',{text:'first'}),event('text',{text:'second'}),stop]),'first\n\nsecond')
  const use = event('tool_use',{tool:'shell',state:{status:'completed'}})
  const denied = event('tool_use',{tool:'shell',state:{status:'error'}})
  run([start,event('tool_use',{tool:'websearch',state:{status:'error',error:'HTTP 402 private-data'}})])
  assert.match(log,/websearch failed \(payment required on this route\)/)
  assert.doesNotMatch(log,/private-data/)
  const report = event('text',{text:'Verified the restored backup.'})
  assert.equal(run([start,use,report,stop]), 'Verified the restored backup.')
  assert.equal(run([start,denied,denied,use,progress,report,stop]), 'Verified the restored backup.')
  assert.equal(run([start,report,progress,stop]), '')
  assert.equal(run([start,denied,progress,stop]), '')
  assert.equal(run([start,event('text',{text:'OC-STATUS: test\nOC-DONE: complete'}),stop]),'OC-DONE: complete')
  assert.equal(run([start,use,answer,stop]), 'OC-DONE: tested')
  assert.equal(run([start,use,progress,stop]), '')
  console.log('Only complete root answers survive terminal validation: OK')
} finally {
  rmSync(root,{force:true,recursive:true})
}
