// OpenCode 2.6.4 normally allows ten retries on a 504. NIM can spend five
// minutes on each one. Change only the provider request, never replay a tool.
export default {
  id: 'snapdragon-nvidia-retry',
  setup(ctx) {
    // Reinforce turn ownership after project instructions, including stale
    // branches. Keep controller text out of the native user transcript.
    ctx.session.hook('context', async event => {
      if (event.model.providerID !== 'nvidia' || !process.env.OC_WORK_DEADLINE_EPOCH) return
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
