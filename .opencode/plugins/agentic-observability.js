import { writeFileSync } from "node:fs"
import { Plugin } from "@opencode/plugin"

const safe = (value) => {
  let text
  try {
    text = typeof value === "string" ? value : JSON.stringify(value ?? "")
  } catch {
    text = String(value ?? "")
  }
  return text
    .replace(/(gh[ps]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-or-v1-[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{20,}|Bearer\s+\S+)/g, "[REDACTED]")
    .replace(/\s+/g, " ")
    .slice(0, 240)
}

const emit = (line) => console.log("[OPENCODE] " + line)

export default Plugin.define({
  id: "agentic-observability",
  setup(ctx) {
    const controller = new AbortController()
    const assistantTextBySession = new Map()
    let rootSessionID = ""

    const persistFinalResponse = (sessionID) => {
      const file = process.env.OC_FINAL_RESPONSE_FILE
      const text = assistantTextBySession.get(sessionID)
      if (!file || typeof text !== "string" || !text.trim()) return
      try {
        writeFileSync(file, text.trimEnd() + "\n", { encoding: "utf8", mode: 0o600 })
      } catch (error) {
        emit("final response persistence failed: " + safe(error))
      }
    }

    void (async () => {
      try {
        for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
          const data = event.data ?? {}
          if (event.type === "session.created") {
            if (!rootSessionID && !data.parentID) rootSessionID = data.sessionID
          } else if (event.type === "session.text.started") {
            if (!rootSessionID) rootSessionID = data.sessionID
            assistantTextBySession.set(data.sessionID, "")
          } else if (event.type === "session.text.delta") {
            const current = assistantTextBySession.get(data.sessionID) ?? ""
            assistantTextBySession.set(data.sessionID, current + (data.delta ?? ""))
          } else if (event.type === "session.text.ended") {
            const current = assistantTextBySession.get(data.sessionID) ?? ""
            assistantTextBySession.set(
              data.sessionID,
              typeof data.text === "string" ? data.text : current,
            )
          } else if (event.type === "session.execution.failed") {
            emit("ERROR " + safe(data.error))
          } else if (event.type === "session.idle" && data.sessionID === rootSessionID) {
            persistFinalResponse(data.sessionID)
          }
        }
      } catch (error) {
        if (!controller.signal.aborted) emit("event stream failed: " + safe(error))
      }
    })()

    return () => controller.abort()
  },
})
