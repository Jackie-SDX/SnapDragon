// OpenCode 2.6.4 normally allows ten retries on a 504. NIM can spend five
// minutes on each one. Change only the provider request, never replay a tool.
import {existsSync,readFileSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'

const read = file => file && existsSync(file) ? readFileSync(file,'utf8').trim() : ''
const section = (file, body) => 'Instructions from: '+file+'\n'+body

export default {
  id: 'snapdragon-nvidia-retry',
  setup(ctx) {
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
      const memory = profile ? [
        'Shared profile. First person refers to the owner.',
        profile,
        'For questions about the owner, draw on this profile across projects. Include concrete projects in different fields and working preferences. Runner hardware and per-task instructions describe a job.'
      ].join('\n') : ''
      // OpenCode renders a system update at the boundary of the new turn.
      // Keep the owner message verbatim, including after compaction. Neither
      // the reminder nor the shared profile is written to the native session.
      const latest = event.messages.findLastIndex(m => m.role === 'user')
      const update = [
        memory,
        'This runner is fresh. Working directory ' + process.cwd() + '. Default to shell without workdir. If a path fails, retry pwd in the default directory.',
        process.env.OC_GENERATED_ARTIFACT_DIR ? 'For public file deliveries write to ' + process.env.OC_GENERATED_ARTIFACT_DIR + '/ (the actual $OC_GENERATED_ARTIFACT_DIR). Verify the files there. The controller adds the download link.' : '',
        'For a check or correction, use a tool now to inspect the exact source requested. Earlier answers can be wrong. Cite the original permalink when asked.',
        composio ? 'Composio is available through execute. Discover operations with JavaScript such as return await tools.composio.COMPOSIO_SEARCH_TOOLS({queries:[{use_case:"describe the operation"}]}) using the live schema. Native websearch billing is separate. Discover public web search here if it fails.' : '',
        'GitHub in shell — verify cross-issue access with gh issue list --state all --limit 5. Use the issue number from the conversation. Search all comments with python3 "$OC_VAULT" comments NUMBER "phrase", or get all linked run logs with python3 "$OC_VAULT" logs NUMBER.',
        'The runner work deadline is ' + new Date(Number(process.env.OC_WORK_DEADLINE_EPOCH)*1000).toISOString() + '.',
        'The next message is the owner\'s current request. Refer to past work only when relevant. For a greeting alone, reply with a short greeting and leave out project recaps.'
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
