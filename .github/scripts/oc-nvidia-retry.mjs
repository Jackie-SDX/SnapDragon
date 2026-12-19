// OpenCode 2.6.4 normally allows ten retries on a 504. NIM can spend five
// minutes on each one. Change only the provider request, never replay a tool.
export default {
  id: 'snapdragon-nvidia-retry',
  setup(ctx) {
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
