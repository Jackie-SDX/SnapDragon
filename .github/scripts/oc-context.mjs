import fs from 'node:fs'
import path from 'node:path'

const env = process.env
const file = name => path.join(env.RUNNER_TEMP, name)
function json(name, fallback) {
  try { return JSON.parse(fs.readFileSync(name, 'utf8')) } catch { return fallback }
}
const event = json(env.GITHUB_EVENT_PATH, {})
const set = (key, value) => fs.appendFileSync(env.GITHUB_ENV, key + '=' + value + '\n')
const clip = (s, n) => {
  if (Buffer.byteLength(s) <= n) return s
  return Buffer.from(s).subarray(0, n-3).toString().replace(/\uFFFD$/, '') + '…'
}

if (process.argv[2] === 'request') {
  const raw = event.comment?.body ?? ''
  const match = raw.match(/^\/(?:oc|opencode)(?:\s+|$)/i)
  if (!match) process.exit(0)
  const text = raw.slice(match[0].length).trim()
  const mode = text.match(/^(remember|forget)(?:\s|$)/i)?.[1]?.toLowerCase() || 'request'
  const active = text || 'Read the current issue or PR with bash "$OC_LOAD_CONTEXT" and address its request.'
  fs.writeFileSync(file('oc-request.txt'), active, {mode: 0o600})
  set('OC_REQUEST_FILE', file('oc-request.txt'))
  set('OC_REQUEST_MODE', mode)
  set('OC_TRIGGER_TIME', event.comment.created_at || '')
  set('OC_TRIGGER_ID', event.comment.id || 0)
  fs.appendFileSync(env.GITHUB_OUTPUT, 'accepted=true\n')
} else {
  // Keep full history available through the indexed reader. The active request
  // is supplied exactly once by the calling script, outside the history budget.
  const budget = Math.max(4096, Number(env.OC_CONTEXT_SEED_BYTES) || 12000)
  const state = json(env.OC_SESSION_STATE_FILE || file('oc-session-state.json'), {})
  const issue = json(file('oc-issue.json'), {})
  const full = fs.readFileSync(file('oc-issue-context-full.md'), 'utf8')
  const ci = full.slice(full.lastIndexOf('## Live CI / GitHub Actions state'))
  const header = ['# Evidence for ' + env.GITHUB_REPOSITORY + '#' + env.TARGET_NUMBER,
    'Use OC_ISSUE_CONTEXT_INDEX_FILE and OC_ISSUE_CONTEXT_FILE for omitted history. Linked evidence is in OC_REFERENCE_CONTEXT_FILE.',
    '## Durable memory', clip(JSON.stringify({
      goal: state.current_request, branch: state.active_branch, head: state.active_head_sha,
      previous: state.previous_phase, previousHead: state.previous_head_sha, next: state.next_action, handoff: state.handoff,
      target: state.target_repository, targetBranch: state.target_branch, checkpoint: state.remote_checkpoint_sha
    }), 3000), '## Issue / PR', clip([issue.title,issue.body].filter(Boolean).join('\n'), 2200)]
  const review = event.comment?.path ? clip(JSON.stringify({path:event.comment.path,
    line:event.comment.line, sha:event.comment.commit_id, hunk:event.comment.diff_hunk}), 1300) : ''
  if (review) header.push(review)
  header.push(clip(ci, 1700))
  const base = clip(header.join('\n'), budget)
  let left = budget - Buffer.byteLength(base)
  const recent = []
  const delta = []
  const comments = ['oc-comments-response.json','oc-review-comments-response.json']
    .flatMap((f, index) => json(file(f), []).flat().filter(c =>
      index !== Number(Boolean(event.comment?.path)) || !event.comment?.id || Number(c.id) < Number(event.comment.id)))
    .filter(c => c?.body && String(c.id) !== String(event.comment?.id) &&
      (!event.comment?.created_at || c.created_at <= event.comment.created_at) &&
      !/^<!-- oc-session-(state|memory):/.test(c.body))
    .sort((a,b) => String(b.created_at).localeCompare(String(a.created_at)))
  {
    for (const c of comments) {
      if (left < 100) break
      const section = clip('\n#' + c.id + ' @' + c.user?.login + '\n' + c.body, Math.min(left,1800))
      recent.unshift(section)
      // An imported transcript predates later replies, including answers to
      // clarification questions. Carry those forward without replaying history.
      if (state.last_processed_comment_id && Number(c.id) > Number(state.last_processed_comment_id) &&
          c.user?.login !== 'github-actions[bot]') delta.unshift(section)
      left -= Buffer.byteLength(section)
    }
  }
  fs.writeFileSync(file('oc-thread-delta.md'), clip(review + delta.join(''), 4000))
  fs.writeFileSync(file('oc-issue-context-seed.md'), base + recent.join(''))
}
