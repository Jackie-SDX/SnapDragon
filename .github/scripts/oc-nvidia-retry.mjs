// OpenCode 2.6.4 normally allows ten retries on a 504. NIM can spend five
// minutes on each one. Change only the provider request, never replay a tool.
import {existsSync,readFileSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'

const read = file => file && existsSync(file) ? readFileSync(file,'utf8').trim() : ''
const section = (file, body) => 'Instructions from: '+file+'\n'+body

export default {
  id: 'snapdragon-nvidia-retry',
  setup(ctx) {
    // The same model sees the same tools. Prevent the specific no-request
    // regression at execution time, even if an old transcript suggests edits.
    const path = process.env.OC_REQUEST_FILE
    const greeting = path && /^(?:hi|hello|hey|hiya|good (?:morning|afternoon|evening))[\s!,.?👋]*$/iu.test(readFileSync(path,'utf8').trim())
    if (greeting) ctx.tool.hook('execute.before', async () => {
      throw Error('The latest message is only a greeting. Reply directly. No action was requested.')
    })
    // Keep repo conventions and tools. Remove just the work branch's copy
    // of the controller playbook. The native transcript stays untouched.
    const protocol = read(process.env.OC_OPERATOR_INSTRUCTIONS)
    const profile = read(process.env.OC_MEMORY_FILE)
    const local = resolve('.opencode/instructions.md')
    const managed = [
      [local, protocol && read(local)],
      [process.env.OC_OPERATOR_INSTRUCTIONS,protocol],
      [process.env.OC_MEMORY_FILE,profile]
    ].filter(([,body]) => body).map(([file,body]) => section(file,body))
    let measured = false
    ctx.session.hook('context', async event => {
      if (event.model.providerID !== 'nvidia' || !process.env.OC_WORK_DEADLINE_EPOCH) return
      for (const part of event.system) {
        for (const block of managed) part.text = part.text.replaceAll(block,'')
      }
      const composio = Object.keys(event.tools || {}).some(name=>/^composio[._]/i.test(name)) ||
        event.system.some(p=>/^- composio(?:$| )|<server name="composio">/im.test(p.text))
      if (!measured) {
        if (process.env.OC_CONTEXT_REPORT) writeFileSync(process.env.OC_CONTEXT_REPORT,
          JSON.stringify({profile:Boolean(profile),playbook:Boolean(protocol),composio}),{mode:0o600})
        measured = true
      }
      if (protocol) event.system.push({text:protocol})
      if (profile) event.system.push({text:'Current cross-project owner profile from the default branch:\n'+profile})
      if (greeting) {
        // Only change this outbound request. OpenCode retains every native
        // message for the next turn, including the greeting and reply.
        const latest = event.messages.findLastIndex(m => m.role === 'user')
        if (latest >= 0) event.messages = event.messages.slice(latest)
        event.system.push({text:'Reply with a short friendly greeting only. Omit project history and status reports.'})
        return
      }
      event.system.push({text: [
        'Follow the latest owner message. Interpret short corrections and references using the surrounding conversation. Keep the original question in scope.',
        'Past assistant claims, session summaries, runner specifications and project restrictions can be stale. A finished project stays finished unless requested.',
        'The runner is disposable. The conversation, cross-project profile, GitHub history and task journal persist.',
        'Use the profile above for questions about the owner. Do not mistake a machine or project for a person.',
        'Verify capability claims with relevant read-only checks. Never assume unlimited access or deny access without testing it.',
        composio ? 'Composio is in the current tool catalog. Use execute and search({namespace:"composio"}) to discover connected operations.' : 'Check available tools and GitHub CLI before making any claim about access.',
        'A greeting alone requires a short greeting and no actions. Never pick up an old task unless the newest message calls for it.',
        'The runner work deadline is ' + new Date(Number(process.env.OC_WORK_DEADLINE_EPOCH)*1000).toISOString() + '.'
      ].join(' ')})
    })
    ctx.session.hook('retry', async event => {
      if (event.model.providerID !== 'nvidia') return
      const timedOut = event.error.status === 504 || /timed out waiting for response headers/i.test(event.error.message)
      // attempt is the upcoming attempt (2 for the first retry).
      if (process.env.OC_NVIDIA_PROBE === '1' || (timedOut && event.attempt > 2)) {
        event.decision = {retry: false}
      }
    })
  }
}
