// Use one configuration in production and the manual connectivity test.
// Install in the disposable runner's config so older work branches get the
// same retry policy, regardless of the project's local plugins.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { homedir } from 'node:os'

// Manual NVIDIA diagnostics have a separate pin. Production passes the
// complete provider/model#variant taken from main, even on restored branches.
const route = process.argv[3] || 'nvidia/' + readFileSync(new URL('./nvidia-model',import.meta.url),'utf8').trim()
const model = route.split('#')[0].slice(route.indexOf('/') + 1)
const file = process.argv[2]
const probe = process.env.OC_NVIDIA_PROBE === '1'
const config = JSON.parse(readFileSync(file,'utf8'))
const plugins = join(process.env.XDG_CONFIG_HOME || join(homedir(),'.config'), 'opencode', 'plugins')
mkdirSync(plugins,{recursive:true})
copyFileSync(new URL('./oc-nvidia-retry.mjs',import.meta.url),join(plugins,'snapdragon-nvidia-retry.js'))

// Wait just beyond the observed 300s gateway cutoff to distinguish HTTP 504
// from a local timeout. Neither timeout applies to an active response stream.
config.provider ??= {}
if (route.startsWith('nvidia/')) config.provider.nvidia = {
  npm: '@ai-sdk/openai-compatible',
  name: 'NVIDIA NIM',
  options: {
    baseURL: 'https://integrate.api.nvidia.com/v1',
    headerTimeout: probe ? 50000 : 315000,
    apiKey: '{env:NVIDIA_API_KEY}'
  },
  models: {
    [model]: {
      name: model,
      reasoning: true,
      // Endpoints use different controls. Super VL defaults to full effort
      // with thinking enabled and no medium_effort or token-budget override.
      ...(model === 'nvidia/nemotron-3.5-super-vl-120b-a12b' ?
        {
          // NVIDIA catalog limits, shared by new and resumed sessions.
          limit: {context: 1048576, output: 131072},
          options: {chat_template_kwargs:{enable_thinking:true}}
        } : {}),
      ...(model === 'moonshotai/kimi-k3.1-pro' ? {options:{reasoningEffort:'max'}} : {})
    }
  }
}
writeFileSync(file,JSON.stringify(config),{mode:0o600})

// OpenCode loads project files AFTER OPENCODE_CONFIG. Older SnapDragon
// branches still register a local mcp-remote process. Override only our
// connector in the last runtime layer. Env/argv contain paths, never headers.
const bridge = config.mcp?.composio
if (bridge?.type === 'remote') {
  const dir = file+'.bridge'
  mkdirSync(dir,{mode:0o700})
  let index = 0
  function ref(value) {
    const name = join(dir,String(index++))
    writeFileSync(name,value,{mode:0o600,flag:'wx'})
    return '{file:'+name+'}'
  }
  const headers = Object.fromEntries(Object.entries(bridge.headers || {}).map(([k,v])=>[k,ref(v)]))
  const composio = {...bridge,url:ref(bridge.url),headers}
  writeFileSync(join(dir,'overlay.json'),JSON.stringify({mcp:{composio}}),{mode:0o600})
}
