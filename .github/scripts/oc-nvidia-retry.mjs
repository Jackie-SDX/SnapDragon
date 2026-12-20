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
      const memory = profile ? 'Shared owner profile from the default branch (first person refers to the owner):\n'+profile : ''
      if (greeting) {
        if (memory) event.system.push({text:memory})
        // Only change this outbound request. OpenCode retains every native
        // message for the next turn, including the greeting and reply.
        const latest = event.messages.findLastIndex(m => m.role === 'user')
        if (latest >= 0) event.messages = event.messages.slice(latest)
        event.system.push({text:'Reply with a short friendly greeting only. Omit project history and status reports.'})
        return
      }
      // OpenCode renders a system update at the boundary of the new turn.
      // Keep the owner message verbatim, including after compaction. Neither
      // the reminder nor the shared profile is written to the native session.
      const latest = event.messages.findLastIndex(m => m.role === 'user')
      const update = [
        memory,
        'Current turn. Prior tasks and assistant claims are history. The next owner message sets the goal. Interpret corrections in context.',
        'Your runner is fresh. Your native conversation, shared owner profile ($OC_MEMORY_FILE), GitHub history and project journal ($OC_KNOWLEDGE_DIR) persist.',
        'For a general question about the owner, base your answer on the profile here. Include concrete projects across different fields and working preferences. Leave out runner hardware and job-specific restrictions.',
        'When asked to check, use a relevant tool now. Verify access before claiming or denying it.',
        composio ? 'Composio is live in execute via search({namespace:"composio"}).' : 'Check available tools and GitHub CLI.',
        'For all logs on an issue, resolve its number from the conversation, even across threads. Call shell with python3 "$OC_VAULT" logs followed by the actual numeric issue ID. Read the resulting files and report coverage. Run metadata is insufficient.',
        'The runner work deadline is ' + new Date(Number(process.env.OC_WORK_DEADLINE_EPOCH)*1000).toISOString() + '.'
      ].join('\n')
      if (latest >= 0) event.messages.splice(latest,0,{role:'system',content:[{type:'text',text:update}]})
      else event.system.push({text:update})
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
