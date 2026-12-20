// The Tool Router REST response supplies a URL. The Composio SDK adds
// x-api-key on the client side. Keep it outside the CLI and project files.
import {createServer} from 'node:http'
import {request} from 'node:https'
import {randomUUID} from 'node:crypto'
import {pathToFileURL} from 'node:url'

const select = (headers, names) => Object.fromEntries(
  names.filter(key => headers[key] !== undefined).map(key => [key, headers[key]]))

export function bridge(url, key, send = request) {
  if (!key || !/^https:\/\/backend\.composio\.dev\/tool_router\/(?:v\d+\/)?[\w-]+\/mcp$/.test(url))
    throw Error('Expected a session on the Composio API origin')
  const route = '/' + randomUUID()
  const server = createServer((req, res) => {
    if (req.url !== route || !['GET','POST','DELETE'].includes(req.method) || req.headers.origin)
      return res.writeHead(403).end()
    const headers = select(req.headers, ['content-type','accept','mcp-session-id','mcp-protocol-version','last-event-id'])
    headers['x-api-key'] = key
    // Fixed destination, no redirects, no forwarded cookies or credentials.
    const upstream = send(url, {method:req.method, headers}, reply => {
      if (reply.statusCode >= 300 && reply.statusCode < 400) {
        reply.resume()
        return res.writeHead(502).end()
      }
      res.writeHead(reply.statusCode, select(reply.headers, ['content-type','mcp-session-id','mcp-protocol-version']))
      reply.on('error', () => res.destroy()).pipe(res)
    })
    upstream.on('error', () => res.headersSent ? res.destroy() : res.writeHead(502).end())
    res.on('close', () => upstream.destroy())
    req.on('error', () => upstream.destroy()).pipe(upstream)
  })
  return {server, route}
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const {server, route} = bridge(process.env.COMPOSIO_MCP_URL, process.env.COMPOSIO_API_KEY)
  server.listen(0, '127.0.0.1', () => console.log('http://127.0.0.1:'+server.address().port+route))
}
