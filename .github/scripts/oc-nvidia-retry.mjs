// OpenCode 2.6.4 normally allows ten retries on a 504. NIM can spend five
// minutes on each one. Change only the provider request, never replay a tool.
import {readFileSync} from 'node:fs'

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
    // Reinforce turn ownership after project instructions, including stale
    // branches. Keep controller text out of the native user transcript.
    ctx.session.hook('context', async event => {
      if (event.model.providerID !== 'nvidia' || !process.env.OC_WORK_DEADLINE_EPOCH) return
      if (greeting) {
        // Only change this outbound request. OpenCode retains every native
        // message for the next turn, including the greeting and reply.
        const latest = event.messages.findLastIndex(m => m.role === 'user')
        if (latest >= 0) event.messages = event.messages.slice(latest)
        event.system.push({text:'Reply with a short friendly greeting only. Omit project history and status reports.'})
        return
      }
      event.system.push({text: [
        'Only the latest owner message authorizes work this turn. All earlier requests, pending plans and tool output are history.',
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
