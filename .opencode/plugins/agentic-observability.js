import { Plugin } from "@opencode/plugin"

// Diagnostics only. The CLI stream owns message boundaries and final capture.
// V2 can shut down after execution.succeeded without emitting session.idle.
export default Plugin.define({
  id: "agentic-observability",
  setup(ctx) {
    const controller = new AbortController()
    void (async () => {
      try {
        for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
          if (event.type === "session.execution.failed") console.log("[OPENCODE] execution failed")
          if (event.type === "session.execution.succeeded") console.log("[OPENCODE] execution succeeded")
        }
      } catch {
        if (!controller.signal.aborted) console.log("[OPENCODE] lifecycle stream ended unexpectedly")
      }
    })()
    return () => controller.abort()
  },
})
