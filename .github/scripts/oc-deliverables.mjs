// Publish explicit deliverables and fixed metadata only. The native transcript
// and live stream stay out of this archive.
import fs from 'node:fs'
import path from 'node:path'
import {createHash} from 'node:crypto'
import {execFileSync} from 'node:child_process'
const e = process.env
const root = path.join(e.RUNNER_TEMP, 'oc-generated')
// A successful HTTP response can be an HTML download page. Only inspect
// likely packages, and never move or delete the original worktree file.
function landingPage(file) {
  if (!/\.(?:apk|apks|aab|xapk|zip|jar)$/i.test(file) || !fs.lstatSync(file).isFile()) return false
  const fd = fs.openSync(file,'r')
  try {
    const prefix = Buffer.alloc(1024)
    const n = fs.readSync(fd,prefix,0,prefix.length,0)
    return /^\s*(?:<!doctype\s+html\b|<html\b)/i.test(prefix.toString('utf8',0,n))
  } finally { fs.closeSync(fd) }
}
if (process.argv[2] === '--check-index') {
  const cwd = process.argv[3]
  const git = (...args) => execFileSync('git',args,{cwd,encoding:'utf8',maxBuffer:64*1024*1024})
  const paths = git('diff','--cached','--no-renames','--diff-filter=AM','--name-only','-z').split('\0')
  for (const rel of paths) {
    if (!rel || !landingPage(path.resolve(cwd,rel))) continue
    git('--literal-pathspecs','reset','-q','--',rel)
    fs.writeFileSync(path.join(e.RUNNER_TEMP,'oc-invalid-package'),'html\n',{mode:0o600})
    console.log('::warning::Excluded HTML masquerading as a package from the automatic checkpoint.')
  }
  process.exit(0)
}

const output = process.argv[2] || path.join(e.RUNNER_TEMP, 'oc-public')
fs.mkdirSync(output, {mode:0o700})
const secrets = ['NVIDIA_API_KEY','UNIVERSAL_TOKEN','OPENCODE_API_KEY','COMPOSIO_API_KEY','GH_TOKEN','GITHUB_TOKEN']
  .map(k => e[k]).filter(Boolean)
const pattern = /(?:nvapi-|gh[pousr]_|github_pat_|sk-|comp_|opencode_|AIza)[\w-]{20,}|Bearer\s+\S{12,}|-----BEGIN (?:\w+ )?PRIVATE KEY-----/
function seconds(file) {
  const src = path.join(e.RUNNER_TEMP,file)
  if (!fs.existsSync(src)) return null
  const value = Number(fs.readFileSync(src,'utf8'))
  return Number.isSafeInteger(value) && value >= 0 ? value : null
}
const files = []
let count = 0
async function collect(dir) {
  if (!fs.lstatSync(dir).isDirectory()) throw Error('Invalid deliverable directory')
  for (const child of fs.readdirSync(dir,{withFileTypes:true})) {
    const file = path.join(dir,child.name)
    if (child.name.startsWith('.') || child.name === 'controller') continue
    if (child.isDirectory()) { await collect(file); continue }
    if (!child.isFile() || fs.lstatSync(file).nlink !== 1) throw Error('Unexpected link or special file in deliverables')
    if (landingPage(file)) throw Error('Generated package contains HTML. Public upload stopped.')
    const dest = path.join(output,'deliverables',path.relative(root,file))
    fs.mkdirSync(path.dirname(dest),{recursive:true})
    fs.copyFileSync(file,dest,fs.constants.COPYFILE_EXCL)
    const sha = createHash('sha256')
    let tail = ''
    for await (const bytes of fs.createReadStream(dest)) {
      sha.update(bytes)
      const chunk = tail + bytes.toString('latin1')
      if (pattern.test(chunk) || secrets.some(secret => chunk.includes(secret))) {
        throw Error('Potential credential in generated files. Public upload stopped.')
      }
      tail = chunk.slice(-4096)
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
  attempt_seconds:Number(e.ATTEMPT_SECONDS || 0), deliverables:count
}, null, 2) + '\n')
