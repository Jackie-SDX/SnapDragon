import assert from 'node:assert/strict'
import {classify, receive} from './oc-reply.mjs'

const env = {GITHUB_REPOSITORY_OWNER:'example', GITHUB_REPOSITORY:'example/repo',
  GITHUB_SERVER_URL:'https://github.com', GITHUB_RUN_ID:'123', GITHUB_RUN_ATTEMPT:'2',
  GH_TOKEN:'github-only', NVIDIA_API_KEY:'nvidia-only'}
const event = body => ({issue:{number:10}, comment:{user:{type:'User', login:'example'},body}})
const owner = event('/oc hi')
const calls = []
let finish_reason = 'stop'
async function request(url, init) {
  const data = JSON.parse(init.body)
  calls.push([url,data])
  if (url.startsWith('https://integrate.api.nvidia.com/')) {
    assert.equal(init.headers.Authorization,'Bearer nvidia-only')
    assert.equal(data.model,'nvidia/nemotron-3.5-lightning-30b-a3b')
    assert.ok(data.messages[0].content.includes('public preferences'))
    assert.ok(!init.body.includes('github-only'))
    return Response.json({choices:[{finish_reason,message:{content:'Welcome!',reasoning_content:'internal'}}]})
  }
  assert.equal(init.headers.Authorization,'Bearer github-only')
  assert.equal(url,'https://api.github.com/repos/example/repo/issues/10/comments')
  assert.ok(data.body.startsWith('<!-- oc-controller-result:run-123 attempt-2 -->'))
  return Response.json({id:23,user:{login:'github-actions[bot]'},...data})
}
for (const text of ['/oc','/oc hi can you fix this?', '/oc hi\ncheck CI','/oc continue','/oc restart hi',
  '/oc new','/oc remember hi','/oc chat','/opencode review', '/oc hey, run tests']) {
  assert.equal(classify(text).mode,'agent')
}
for (const text of ['/oc HI!','/opencode Hello SnapDragon','/OC\r\nhey 👋','/oc hi  ']) {
  assert.equal(classify(text).mode,'greeting')
}
assert.equal(await receive(env,owner,request),'greeting')
assert.equal(calls.length,2)
assert.equal(calls[0][1].messages[1].content,'hi')
assert.equal(calls[1][1].body.split('\n')[1],'Welcome!')
assert.equal(await receive(env,event('/oc chat What is a package?'),request),'chat')
assert.equal(calls[2][1].messages[1].content,'What is a package?')
assert.equal(await receive(env,event('/oc hi\nreview the PR'),request),'agent')
assert.equal(calls.length,5)
assert.match(calls[4][1].body,/Request received/)
const bad = event('/oc hi')
bad.comment.user.login = 'stranger'
await assert.rejects(receive(env,bad,request))
assert.equal(calls.length,5)
finish_reason = 'length'
await assert.rejects(receive(env,owner,request))
assert.doesNotMatch(calls.at(-1)[1].body,/Welcome|internal/)
console.log('Owner-only chat, real task routing, partial answers and receipt: OK')
