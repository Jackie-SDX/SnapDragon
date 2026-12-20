import assert from "node:assert/strict"
import { cpSync, existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { pathToFileURL } from "node:url"

import plugin from './oc-nvidia-retry.mjs'

// Tool outputs must be the last thing the model sees, even after consecutive errors.
{
  const hooks = {}
  process.env.OC_WORK_DEADLINE_EPOCH = '2000000000'
  plugin.setup({tool:{transform(){}},session:{hook:(name,cb)=>{hooks[name]=cb}}})
  const turn = [
    {role:'user',content:'Check my backup.'},
    {role:'tool',content:'Access denied.'},
    {role:'assistant',content:'Checking the next source.'},
    {role:'tool',content:[{type:'tool-result',result:{value:'Permission denied.'}}]}
  ]
  for (const providerID of ['nvidia','opencode']) {
    const event = {model:{providerID},system:[],messages:structuredClone(turn)}
    await hooks.context(event)
    assert.match(JSON.stringify(event.messages[0]), /The runner work deadline is/)
    assert.deepEqual(event.messages.slice(-turn.length),turn)
    assert.doesNotMatch(JSON.stringify(event),/OC-(BLOCKED|DONE)|Two consecutive/)
  }
  delete process.env.OC_WORK_DEADLINE_EPOCH
}

const root = mkdtempSync(join(tmpdir(), "opencode-v2-plugin-test-"))
try {
  const project = join(root, "project")
  const pluginDir = join(project, ".opencode", "plugins")
  const sdkDir = join(project, ".opencode", "node_modules", "@opencode", "plugin")
  mkdirSync(pluginDir, { recursive: true })
  mkdirSync(sdkDir, { recursive: true })

  writeFileSync(join(sdkDir, "package.json"), JSON.stringify({
    name: "@opencode/plugin",
    type: "module",
    exports: "./index.js",
  }))
  writeFileSync(join(sdkDir, "index.js"), "export const Plugin = { define: (definition) => definition }\n")

  const sourcePlugin = join(process.cwd(), ".opencode", "plugins", "agentic-observability.js")
  const testPlugin = join(pluginDir, "agentic-observability.mjs")
  cpSync(sourcePlugin, testPlugin)

  const output = join(root, "final-response.md")
  process.env.OC_FINAL_RESPONSE_FILE = output

  const events = [
    { type: "session.created", data: { sessionID: "ses_root" } },
    { type: "session.created", data: { sessionID: "ses_child", parentID: "ses_root" } },
    {
      type: "session.text.started",
      data: { sessionID: "ses_child", assistantMessageID: "msg_child", ordinal: 0 },
    },
    {
      type: "session.text.delta",
      data: { sessionID: "ses_child", assistantMessageID: "msg_child", ordinal: 0, delta: "Child output" },
    },
    {
      type: "session.text.ended",
      data: { sessionID: "ses_child", assistantMessageID: "msg_child", ordinal: 0, text: "Child response" },
    },
    { type: "session.idle", data: { sessionID: "ses_child" } },
  ]

  const { default: plugin } = await import(pathToFileURL(testPlugin).href)
  assert.equal(plugin.id, "agentic-observability")
  const logged = []
  const original = console.log
  console.log = line => logged.push(line)
  const cleanup = plugin.setup({
    event: {
      subscribe: async function* () {
        for (const event of events) yield event
        await new Promise((resolve) => setTimeout(resolve, 20))
        assert.equal(existsSync(output), false, "a subagent idle event must not persist the main response")
        yield {
          type: "session.text.started",
          data: { sessionID: "ses_root", assistantMessageID: "msg_root", ordinal: 0 },
        }
        yield {
          type: "session.text.delta",
          data: { sessionID: "ses_root", assistantMessageID: "msg_root", ordinal: 0, delta: "Partial output" },
        }
        yield {
          type: "session.text.ended",
          data: { sessionID: "ses_root", assistantMessageID: "msg_root", ordinal: 0, text: "Final V2 response" },
        }
        yield { type: "session.execution.succeeded", data: { sessionID: "ses_root" } }
        yield { type: "session.execution.failed", data: { sessionID: "ses_other", error: "private content" } }
      },
    },
  })
  await new Promise((resolve) => setTimeout(resolve, 80))
  console.log = original
  assert.equal(existsSync(output), false, "only the controller may write the final answer")
  assert.deepEqual(logged, ["[OPENCODE] execution succeeded", "[OPENCODE] execution failed"])
  cleanup()
  console.log("OpenCode lifecycle reporting without a competing writer: OK")
} finally {
  delete process.env.OC_FINAL_RESPONSE_FILE
  rmSync(root, { recursive: true, force: true })
}
