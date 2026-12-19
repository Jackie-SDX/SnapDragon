// One public, editable document. Use its original blob SHA as GitHub's write
// precondition so changes from another thread or the owner cannot be lost.
import { execFileSync } from 'node:child_process'
import { readFileSync, lstatSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const path = '.opencode/memory.md'
export function validate(old, draft, explicit) {
  if (draft === old) return 'unchanged'
  if (!draft.startsWith('# ') || !draft.endsWith('\n') || Buffer.byteLength(draft) > 8192 ||
      /[\x00-\x08\x0b-\x1f\x7f]|\{(?:env|file):|<!--|https?:\/\/|\S+@\S+\.|(?:gh[pousr]_|github_pat_|sk-|nvapi-|comp_|opencode_|AIza)[\w-]{16,}|Bearer\s+\S+|PRIVATE KEY/i.test(draft)) {
    throw Error('Unsafe or oversized memory')
  }
  const lines = draft.split('\n').filter(line => line.startsWith('- '))
  if (new Set(lines.map(line => line.toLowerCase().trim())).size !== lines.length) throw Error('Repeated note')
  if (!explicit && (!draft.startsWith(old) || !/^- [^\n]{8,360}\n$/u.test(draft.slice(old.length)))) {
    throw Error('Automatic lessons must append a single concise bullet')
  }
  return 'changed'
}

export function save(env, run = execFileSync) {
  const file = join(env.RUNNER_TEMP, 'oc-memory.md')
  const stat = lstatSync(file)
  if (!stat.isFile() || stat.nlink !== 1 || stat.size > 8192) throw Error('Invalid draft')
  const draft = readFileSync(file, 'utf8')
  const old = run('git', ['show', 'HEAD:' + path], {encoding:'utf8'})
  const explicit = ['remember','forget'].includes(env.OC_REQUEST_MODE)
  if (validate(old, draft, explicit) === 'unchanged') return 'unchanged'
  const sha = run('git', ['rev-parse', 'HEAD:' + path], {encoding:'utf8'}).trim()
  const branch = env.OC_DEFAULT_BRANCH
  const api = '/repos/' + env.GITHUB_REPOSITORY + '/contents/' + path
  const content = Buffer.from(draft).toString('base64')
  const opts = {encoding:'utf8', timeout:30000, stdio:['pipe','pipe','pipe']}
  try {
    run('gh', ['api', '--method', 'PUT', api, '--input', '-'], {
      ...opts, input:JSON.stringify({branch, sha, content, message:'Update shared OpenCode memory'})
    })
  } catch {
    // An ambiguous network failure can follow a successful write. Read back
    // before deciding, and never replay a write with a newer SHA.
  }
  const remote = JSON.parse(run('gh', ['api', api + '?ref=' + encodeURIComponent(branch)], opts))
  if (remote.content?.replace(/\s/g,'') !== content) throw Error('Unverified profile update')
  return 'saved'
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    console.log(save(process.env))
  } catch {
    // Provider errors may contain the draft. Keep them out of public logs.
    console.log('unverified')
    process.exitCode = 1
  }
}
