// OpenCode 2.6.4 normally allows ten retries on a 504. NIM can spend five
// minutes on each one. Change only the provider request, never replay a tool.
import {existsSync,readFileSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'

const read = file => file && existsSync(file) ? readFileSync(file,'utf8').trim() : ''
const section = (file, body) => 'Instructions from: '+file+'\n'+body

// Repeated denials are evidence for the model to consider. Never disable
// tools, infer the user's intent, or copy untrusted output into instructions.
export function reviewAfterTools(messages) {
  let denied = 0
  for (let i=messages.length-1; i>=0 && denied<2; i--) {
    const m = messages[i]
    if (m.role === 'user') break
    if (m.role !== 'tool') continue
    const text = typeof m.content === 'string' ? m.content :
      m.content.map(p=>JSON.stringify(p.result ?? p.text ?? '')).join('\n')
    if (!/\b(?:access denied|login required|authentication required|unauthorized|forbidden|permission denied)\b/i.test(text)) break
    denied++
  }
  if (denied === 2) return [
    'Two consecutive tool results indicate an access barrier. Account for the evidence you already have.',
    'If completion requires the owner to authenticate, give the terminal response now. Begin with OC-BLOCKED: and include verified partial results, exact measurements and what could not be verified.',
    'Use another tool only if it makes progress on a distinct authorized route or an independent part of the request.'
  ].join(' ')
  return [
    'Check the latest owner request against actual tool results. Continue when another authorized step can make progress. Do not repeat equivalent failed calls.',
    'A successful command alone cannot prove delivery. Verify file contents. Curl reports bytes and bytes/s.',
    'End with exactly one outcome. If blocked, begin the final reply with OC-BLOCKED: and report the evidence, requested measurements and remaining gap. If complete, begin with OC-DONE: and give the verified result.'
  ].join(' ')
}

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
    // Show the router's real input schema on the first request. All other
    // connected operations stay available through the same Code Mode catalog.
    ctx.tool.transform(tools => {
      for (const item of tools.list()) {
        if (item.options?.namespace !== 'composio' || item.name !== 'COMPOSIO_SEARCH_TOOLS') continue
        tools.update(item.id, tool => {
          const current = tool.options.codemode
          tool.options = {...tool.options,codemode:{...(typeof current === 'object' ? current : {}),pinned:true}}
        })
      }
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
      const router = event.system.some(p=>p.text.includes('tools.composio.COMPOSIO_SEARCH_TOOLS('))
      const update = [
        memory,
        'Current turn. Prior tasks and assistant claims are history. The next owner message sets the goal. Interpret corrections in context.',
        'Your runner is fresh. Your native conversation, shared owner profile ($OC_MEMORY_FILE), GitHub history and project journal ($OC_KNOWLEDGE_DIR) persist.',
        'For a general question about the owner, base your answer on the profile here. Include concrete projects across different fields and working preferences. Leave out runner hardware and job-specific restrictions.',
        'When asked to check, use a relevant tool now. Verify access before claiming or denying it. For example, test cross-issue access with gh issue list --state all --limit 5 and inspect the result.',
        router ? 'Composio is live. Call execute with JavaScript: return await tools.composio.COMPOSIO_SEARCH_TOOLS({queries:[{use_case:"describe the actual operation here"}]}). Use the schema shown above. Never call search as a standalone tool.' :
          composio ? 'Use execute with JavaScript: return search({namespace:"composio"}). Never call search as a standalone tool.' : 'Check available tools and GitHub CLI.',
        'Use the requested integration and verify its result. For all logs on an issue, resolve its number from the conversation, even across threads. Call shell with python3 "$OC_VAULT" logs followed by the actual numeric issue ID.',
        'Install missing tools. Try alternative sources within the requested scope. Leave unrelated projects out of the reply.',
        'The runner work deadline is ' + new Date(Number(process.env.OC_WORK_DEADLINE_EPOCH)*1000).toISOString() + '.'
      ].join('\n')
      if (latest >= 0) event.messages.splice(latest,0,{role:'system',content:[{type:'text',text:update}]})
      else event.system.push({text:update})
      // One transient reminder after the latest tool batch. A long output can
      // bury the requested deliverable. Never store prompts as owner turns.
      if (event.messages.at(-1)?.role === 'tool') {
        const review = reviewAfterTools(event.messages)
        event.messages.push({role:'system',content:[{type:'text',text:review}]})
      }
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
