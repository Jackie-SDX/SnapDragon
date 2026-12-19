import assert from 'node:assert/strict'
import { mkdtempSync, rmSync, writeFileSync, readFileSync, symlinkSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { save, validate } from './oc-memory.mjs'

const dir = mkdtempSync(join(tmpdir(),'oc-memory-'))
const env = {RUNNER_TEMP:dir, GITHUB_REPOSITORY:'example/repo', OC_DEFAULT_BRANCH:'main'}
const draft = join(dir,'oc-memory.md')
const baseline = readFileSync('.opencode/memory.md','utf8')
const next = baseline + '- Use the verified release asset on Linux.\n'
const encode = s => Buffer.from(s).toString('base64')
const sha = 'a'.repeat(40)
let remote = baseline
let writes = 0
let disconnect = false
function run(cmd, args, options) {
  if (cmd === 'git') return args[0] === 'show' ? baseline : sha + '\n'
  assert.equal(cmd, 'gh')
  if (args[1] === '--method') {
    writes++
    assert.deepEqual(args, ['api','--method','PUT','/repos/example/repo/contents/.opencode/memory.md','--input','-'])
    const data = JSON.parse(options.input)
    assert.equal(data.sha,sha)
    assert.equal(data.branch,'main')
    if (remote !== baseline) throw Error('409')
    remote = Buffer.from(data.content,'base64').toString()
    if (disconnect) throw Error('connection lost after write')
  }
  return JSON.stringify({content:encode(remote)})
}
try {
  writeFileSync(draft,baseline)
  assert.equal(save(env,run),'unchanged')
  assert.equal(writes,0)
  writeFileSync(draft,next)
  assert.equal(save(env,run),'saved')
  assert.equal(remote,next)
  remote = 'new owner changes'
  assert.throws(() => save(env,run),/Unverified/)
  assert.equal(remote,'new owner changes')
  remote = baseline
  disconnect = true
  assert.equal(save(env,run),'saved')
  assert.equal(writes,3)
  const change = baseline.replace(/^# .+/,'# Updated profile')
  assert.throws(() => validate(baseline,change,false))
  assert.equal(validate(baseline,change,true),'changed')
  for (const note of ['{env:API_KEY}', 'Bearer abcdefgh', 'sk-'+'k'.repeat(28), 'a'.repeat(8192), 'https://example.com']) {
    assert.throws(() => validate(baseline,baseline + '- ' + note + '\n',true))
  }
  assert.throws(() => validate(baseline,next + '- Use the verified release asset on Linux.\n',true))
  rmSync(draft)
  symlinkSync('.opencode/memory.md',draft)
  assert.throws(() => save(env,run))
  console.log('Shared profile validation, concurrency and read-back: OK')
} finally {
  rmSync(dir,{recursive:true,force:true})
}
