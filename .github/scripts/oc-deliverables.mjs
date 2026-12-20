// Publish explicit deliverables and fixed metadata only. The native transcript
// and live stream stay out of this archive.
import fs from 'node:fs'
import path from 'node:path'
import {createHash} from 'node:crypto'
const e = process.env
const root = path.join(e.RUNNER_TEMP, 'oc-generated')
const output = process.argv[2] || path.join(e.RUNNER_TEMP, 'oc-public')
fs.mkdirSync(output, {mode:0o700})
const secrets = ['NVIDIA_API_KEY','UNIVERSAL_TOKEN','OPENCODE_API_KEY','COMPOSIO_API_KEY','GH_TOKEN','GITHUB_TOKEN']
  .map(k => e[k]).filter(Boolean)
const overlap = Math.max(1, ...secrets.map(value => value.length))
function seconds(file) {
  const src = path.join(e.RUNNER_TEMP,file)
  if (!fs.existsSync(src)) return null
  const value = Number(fs.readFileSync(src,'utf8'))
  return Number.isSafeInteger(value) && value >= 0 ? value : null
}
const files = []
let count = 0, omitted = 0
async function collect(dir) {
  if (!fs.lstatSync(dir).isDirectory()) throw Error('Invalid deliverable directory')
  for (const child of fs.readdirSync(dir,{withFileTypes:true})) {
    const file = path.join(dir,child.name)
    if (child.name.startsWith('.') || child.name === 'controller') continue
    if (child.isDirectory()) { await collect(file); continue }
    if (!child.isFile() || fs.lstatSync(file).nlink !== 1) throw Error('Unexpected link or special file in deliverables')
    const dest = path.join(output,'deliverables',path.relative(root,file))
    fs.mkdirSync(path.dirname(dest),{recursive:true})
    fs.copyFileSync(file,dest,fs.constants.COPYFILE_EXCL)
    const sha = createHash('sha256')
    let tail = '', containsToken = false
    for await (const bytes of fs.createReadStream(dest)) {
      sha.update(bytes)
      const chunk = tail + bytes.toString('latin1')
      if (secrets.some(secret => chunk.includes(secret))) {
        containsToken = true
        break
      }
      tail = chunk.slice(-overlap)
    }
    if (containsToken) {
      fs.unlinkSync(dest)
      omitted++
      console.warn('::warning::Omitted a file containing a runner token. Packaging the remaining files.')
      continue
    }
    files.push([path.relative(root,file),sha.digest('hex')])
    count++
  }
}
if (fs.existsSync(root)) await collect(root)
fs.writeFileSync(path.join(output,'run.json'), JSON.stringify({
  schema_version:2, run_id:e.GITHUB_RUN_ID, attempt:e.GITHUB_RUN_ATTEMPT,
  issue:Number(e.TARGET_NUMBER), version:e.OC_VERSION, controller_sha:e.OC_INITIAL_SHA,
  start_sha:e.OC_SESSION_START_SHA, checkpoint_sha:e.OC_VERIFIED_CHECKPOINT || null,
  agent_outcome:e.A1 || 'not_started', termination:e.TERMINATION_REASON || 'setup_failed',
  setup_seconds:seconds('oc-setup-seconds'), first_event_seconds:seconds('oc-first-event-seconds'),
  delivery_digest:count ? createHash('sha256').update(JSON.stringify(files.sort())).digest('hex') : null,
  attempt_seconds:Number(e.ATTEMPT_SECONDS || 0), deliverables:count, omitted
}, null, 2) + '\n')
