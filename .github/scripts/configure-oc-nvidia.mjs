// Use one configuration in production and the manual connectivity test.
// Install in the disposable runner's config so older work branches get the
// same retry policy, regardless of the project's local plugins.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { homedir } from 'node:os'

const model = readFileSync(new URL('./nvidia-model',import.meta.url),'utf8').trim()
const file = process.argv[2]
const probe = process.env.OC_NVIDIA_PROBE === '1'
const config = JSON.parse(readFileSync(file,'utf8'))
const plugins = join(process.env.XDG_CONFIG_HOME || join(homedir(),'.config'), 'opencode', 'plugins')
mkdirSync(plugins,{recursive:true})
copyFileSync(new URL('./oc-nvidia-retry.mjs',import.meta.url),join(plugins,'snapdragon-nvidia-retry.js'))

// Wait just beyond the observed 300s gateway cutoff to distinguish HTTP 504
// from a local timeout. Neither timeout applies to an active response stream.
config.provider ??= {}
config.provider.nvidia = {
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
      // Lightning reasons by default. Only Kimi accepts the max effort setting here.
      ...(model === 'moonshotai/kimi-k3.1-pro' ? {options:{reasoningEffort:'max'}} : {})
    }
  }
}
writeFileSync(file,JSON.stringify(config),{mode:0o600})
