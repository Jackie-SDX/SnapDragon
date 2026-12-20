import assert from 'node:assert/strict'
import {once} from 'node:events'
import {Readable, Writable} from 'node:stream'
import {bridge} from './oc-composio.mjs'

const url = 'https://backend.composio.dev/tool_router/v3/trs_example/mcp'
for (const invalid of [url.replace('backend.', 'app.'), url+'?param',url+'/other',url.replace('trs_example','..')])
  assert.throws(() => bridge(invalid,'fixture'))

let count = 0
const {server, route} = bridge(url, 'fixture', (target, options, respond) => {
  count++
  assert.equal(target, url)
  assert.equal(options.method,'POST')
  assert.equal(options.headers['x-api-key'],'fixture')
  assert.equal(options.headers['mcp-session-id'],'test-id')
  assert.ok(!options.headers.authorization && !options.headers.cookie)
  const chunks = []
  return new Writable({
    write(data,_,done) { chunks.push(data); done() },
    final(done) {
      assert.equal(Buffer.concat(chunks).toString(), 'hello')
      const reply = Readable.from(['response'])
      reply.statusCode = count === 1 ? 200 : 307
      reply.headers = {'mcp-session-id':'reply-id',location:'https://example.invalid', 'set-cookie':'private'}
      respond(reply)
      done()
    }
  })
})
server.listen(0,'127.0.0.1')
await once(server,'listening')
try {
  const local = 'http://127.0.0.1:'+server.address().port+route
  const opts = {method:'POST', body:'hello', headers:{authorization:'ignored',cookie:'ignored','mcp-session-id':'test-id'}}
  assert.equal((await fetch(local+'/bad',opts)).status,403)
  assert.equal((await fetch(local,{headers:{origin:'https://example.invalid'}})).status,403)
  const response = await fetch(local,opts)
  assert.equal(response.headers.get('mcp-session-id'),'reply-id')
  assert.equal(response.headers.get('set-cookie'),null)
  assert.equal(response.headers.get('location'),null)
  assert.equal(await response.text(),'response')
  assert.equal((await fetch(local,opts)).status,502)
  assert.equal(count,2)
} finally {
  server.close()
}
console.log('Composio authenticated session, streaming and fixed origin: OK')
