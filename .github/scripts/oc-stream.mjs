// The CLI JSON stream is the only source of publishable text. Keep it separate
// from the human-readable log and wait for a terminal root message.
import { createInterface } from 'node:readline'
import { writeFileSync } from 'node:fs'

const [idFile, candidate, started, restored] = process.argv.slice(2)
const env = process.env
const secrets = ['COMPOSIO_API_KEY', 'COMPOSIO_MCP_URL', 'COMPOSIO_MCP_HEADERS_JSON',
  'NVIDIA_API_KEY', 'GITHUB_TOKEN', 'GH_TOKEN', 'UNIVERSAL_TOKEN', 'OPENCODE_API_KEY'].map(k => env[k])
try { secrets.push(...Object.values(JSON.parse(env.COMPOSIO_MCP_HEADERS_JSON || '{}'))) } catch { /* optional */ }
function clean(value) {
  let line = String(value ?? '')
  for (const secret of secrets) if (secret) line = line.replaceAll(secret, '[REDACTED]')
  return line.replace(/(?:gh[pousr]_|github_pat_|sk-|nvapi-|opencode_|comp_|AIza)[\w-]{20,}|Bearer\s+\S+/gi, '[REDACTED]')
    .replace(/\r/g, '').trimEnd()
}

let root = restored || ''
let current = ''
let parts = []
let answer = ''
let usedTools = false
let failed = false
let first = true
const headerTimeout = event => /timed out waiting for response headers/i.test(event.error?.data?.message || event.error?.message || '')
const failureFile = candidate + '.failure'
const emit = (prefix, text) => {
  for (const line of clean(text).split('\n')) console.log(prefix + line)
}
const labels = { bash: 'Ran command', shell: 'Ran command', read: 'Read file', edit: 'Edit file',
  write: 'Edit file', patch: 'Edit file', grep: 'Search', glob: 'Search', websearch: 'Search', webfetch: 'Search' }

for await (const line of createInterface({input: process.stdin, crlfDelay: Infinity})) {
  let event
  try { event = JSON.parse(line) } catch {
    if (line) emit('[OC] ', line)
    continue
  }
  if (!event || typeof event !== 'object') continue
  const {type, part: p = {}} = event
  const sid = event.sessionID || event.sessionId || p.sessionID
  const elapsed = Math.max(0, Math.floor(Date.now()/1000) - Number(started))
  const clock = '[' + new Date(elapsed * 1000).toISOString().slice(11,19) + '] '
  if (!root && type === 'step_start' && !event.parentID && /^ses_[\w-]+$/.test(sid)) {
    root = sid
    writeFileSync(idFile, root + '\n')
  }
  // V2 emits step_start for a scheduled retry even when no headers arrived.
  // Count only actual content or a tool invocation as model activity.
  if (type === 'retry') {
    const delay = Math.max(0, Math.ceil((Number(event.nextRetryAt) - Date.now())/1000))
    const attempt = Number(event.attempt)
    const reason = headerTimeout(event) ? 'response header timeout' :
      Number.isInteger(event.error?.status) ? 'HTTP ' + event.error.status : 'transient request error'
    emit(clock + '⚠ Warning: ', `Provider retry ${attempt} in ${delay}s (${reason}).${first ? ' Still waiting for model output.' : ''}`)
    continue
  }
  if (first && ((['reasoning','text'].includes(type) && p.text) || type === 'tool_use')) {
    first = false
    if (env.OC_FIRST_EVENT_FILE) writeFileSync(env.OC_FIRST_EVENT_FILE,String(elapsed),{mode:0o600})
    console.log(clock + 'first model event at +' + elapsed + 's')
    if (elapsed > 60) console.log('⚠ Warning: first model event delayed')
  }
  const main = !sid || sid === root
  if (type === 'error') {
    if (main) {
      failed = true
      if (event.error?.status === 504) {
        writeFileSync(failureFile, first ? 'gateway_no_response' : 'gateway_timeout', {mode: 0o600})
      } else if (headerTimeout(event)) {
        writeFileSync(failureFile, first ? 'provider_no_response' : 'provider_header_timeout', {mode: 0o600})
      }
    }
    emit('✗ Error: ', event.error?.data?.message || event.error?.message || 'OpenCode reported an error.')
  }
  if (type === 'reasoning' && p.text) emit(clock + '🧠 : ', p.text)
  if (type === 'tool_use') {
    if (main) usedTools = true
    const s = p.state || {}
    const i = s.input || {}
    const tool = p.tool || 'tool'
    if (s.status === 'running' || s.status === 'pending') {
      emit(clock + '👾 : ' + (labels[tool] || 'Tool call') + ': ', s.title || i.command || i.cmd || i.filePath || i.path || i.pattern || tool)
    } else if (s.status === 'completed') {
      const code = s.metadata?.exit ?? s.metadata?.exitCode ?? s.exitCode
      const detail = []
      if (code != null) detail.push('exit ' + code)
      if (s.time?.end != null && s.time.start != null) detail.push((s.time.end-s.time.start)/1000+'s')
      emit(clock + '✓ ', tool + ' completed' + (detail.length ? ' (' + detail.join(', ') + ')' : ''))
    } else if (s.status === 'error') emit(clock + '✗ Error: ', tool + ' failed')
  }
  if (!main || !root) continue
  if (type === 'step_start') {
    current = p.messageID
    parts = []
    answer = ''
  }
  if (!current || p.messageID !== current) continue
  if (type === 'text' && !p.synthetic && !p.ignored && !p.metadata?.compaction_continue && p.text) {
    const text = clean(p.text).trim()
    if (/^OC-(STATUS|PLAN|DONE):/m.test(text)) emit(clock + '📝 ', text)
    parts.push(text)
  }
  if (type === 'step_finish') {
    const text = parts.join('\n\n').trim()
    // A final message can contain progress followed by a separate OC-DONE block.
    const done = text.match(/^OC-DONE:[ \t]*([\s\S]*)/m)
    const blocked = text.match(/^OC-BLOCKED:/m)
    const progress = /^OC-(STATUS|PLAN):/m.test(text)
    if (p.reason === 'stop' && !p.synthetic && !p.ignored) {
      if (blocked) answer = text.slice(blocked.index)
      else if (done?.[1].trim()) answer = text.slice(done.index)
      else if (!progress && !done && text) {
        // A clean CLI stop alone is not evidence that a tool task finished.
        // Preserve unmarked answers for review and retain the native session.
        answer = usedTools ? 'OC-UNVERIFIED: '+text : text
      }
    }
    current = ''
  }
}
if (!failed && answer) writeFileSync(candidate, answer + '\n', {mode: 0o600})
else if (failed) process.exitCode = 1
