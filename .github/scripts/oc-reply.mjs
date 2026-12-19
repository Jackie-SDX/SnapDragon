// Handle stand-alone conversations outside the durable agent queue. A comment
// containing any task after a greeting must still reach the full agent.
import { readFileSync, appendFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

export function classify(body) {
  const command = /^\/(?:oc|opencode)(?:\s+|$)/i.exec(body)
  if (!command) throw Error('Invalid trigger')
  const message = body.slice(command[0].length).trim()
  if (/^(?:hi|hello|hey|howdy|good (?:morning|afternoon|evening)|thanks|thank you)(?:[, ]+snapdragon)?[.!? 👋😊🙏]*$/iu.test(message)) {
    return {mode:'greeting', message}
  }
  const chat = /^chat\s+([\s\S]+)$/i.exec(message)
  return chat ? {mode:'chat', message:chat[1]} : {mode:'agent'}
}

export async function converse({mode,message}, profile, key, request = fetch) {
  if (!key) throw Error('NVIDIA key unavailable')
  const response = await request('https://integrate.api.nvidia.com/v1/chat/completions', {
    method:'POST',
    signal:AbortSignal.timeout(mode === 'greeting' ? 8000 : 15000),
    headers:{Authorization:'Bearer ' + key, 'Content-Type':'application/json'},
    body:JSON.stringify({
      model:'nvidia/nemotron-3.5-lightning-30b-a3b',
      chat_template_kwargs:{enable_thinking:false},
      max_tokens:mode === 'greeting' ? 96 : 1024,
      messages:[
        {role:'system', content:'You are SnapDragon in a public GitHub thread. Reply naturally and briefly. For greetings use one friendly sentence. This quick chat has no tools or thread history. Never claim to have taken action. For work requiring tools suggest /oc followed by the task. Use the public preferences below as background only.\n' + profile},
        {role:'user',content:message}
      ]
    })
  })
  if (!response.ok) throw Error('HTTP ' + response.status)
  const choice = (await response.json()).choices?.[0]
  const answer = choice?.message?.content?.trim()
  if (choice?.finish_reason !== 'stop' || !answer || answer.includes(key) ||
      /<think|<!--|(?:gh[pousr]_|github_pat_|nvapi-|sk-|comp_)[\w-]{18,}/i.test(answer)) {
    throw Error('Missing or unsafe answer')
  }
  return answer.replace(/@(?=[\w-])/g, '@\u200b')
}

export async function receive(env, event, request = fetch) {
  const {comment} = event
  const thread = event.issue?.number ?? event.pull_request?.number
  if (!Number.isSafeInteger(thread) || comment.user.type !== 'User' ||
      comment.user.login !== env.GITHUB_REPOSITORY_OWNER) throw Error('Invalid owner or thread')
  const input = classify(comment.body)
  const repo = env.GITHUB_REPOSITORY
  const run = env.GITHUB_RUN_ID
  const marker = '<!-- oc-controller-result:run-' + run + ' attempt-' + env.GITHUB_RUN_ATTEMPT + ' -->'
  const url = env.GITHUB_SERVER_URL + '/' + repo + '/actions/runs/' + run
  const agent = input.mode === 'agent'
  let text, failed = false
  if (agent) {
    text = 'Request received. [Follow the OpenCode run](' + url + ').'
  } else {
    const start = Date.now()
    try {
      text = await converse(input, readFileSync('.opencode/memory.md','utf8'), env.NVIDIA_API_KEY, request)
      console.log('Lightning completed the reply in ' + (Date.now()-start) + ' ms')
    } catch (err) {
      failed = true
      const reason = /^HTTP \d+$/.test(err.message) ? err.message : err.name === 'TimeoutError' ? 'timeout' : 'unavailable'
      text = 'Quick chat could not get an answer from NVIDIA (' + reason + '). [Run log](' + url + ')'
    }
  }
  const body = marker + '\n' + text
  try {
    const res = await request('https://api.github.com/repos/' + repo + '/issues/' + thread + '/comments', {
      method:'POST', signal:AbortSignal.timeout(8000),
      headers:{Authorization:'Bearer ' + env.GH_TOKEN,'Content-Type':'application/json'},
      body:JSON.stringify({body})
    })
    if (!res.ok) throw Error('GitHub HTTP ' + res.status)
    const saved = await res.json()
    if (!saved.id || saved.user?.login !== 'github-actions[bot]' || saved.body !== body) throw Error('Unverified reply')
    console.log('Published ' + input.mode + ' comment ' + saved.id + ' at ' + saved.created_at)
  } catch {
    if (!agent) throw Error('Cannot verify GitHub reply')
    console.log('::warning::Early receipt unavailable. Continue with the agent.')
  }
  if (failed) throw Error('No complete quick answer')
  return input.mode
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const mode = await receive(process.env, JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH,'utf8')))
  appendFileSync(process.env.GITHUB_OUTPUT,'mode=' + mode + '\n')
}
