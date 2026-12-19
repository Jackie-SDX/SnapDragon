// A disposable worker receives a run-scoped key. Only setup and maintenance
// steps have the dedicated root. V1 decryption exists for migration alone.
import { createCipheriv, createDecipheriv, createHash, hkdfSync, randomBytes } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { gzipSync, gunzipSync } from 'node:zlib'

const [mode, input, output] = process.argv.slice(2)
const e = process.env
const repo = e.GITHUB_REPOSITORY
const target = e.TARGET_NUMBER
const run = e.OC_NATIVE_SESSION_RUN_ID
const sid = e.OC_NATIVE_SESSION_ID
const pack = (...args) => Buffer.from(JSON.stringify(args))
const scope = pack('snapdragon/v2', 'session', repo, target, run)
const save = (file, bytes) => writeFileSync(file, bytes, {mode:0o600,flag:'wx'})
function kid(root) {
  if (!root || root.length < 32) throw Error()
  return createHash('sha256').update('oc-session-key/v2:').update(root).digest('hex').slice(0,24)
}
function derive(root) {
  return {id:kid(root), key:Buffer.from(hkdfSync('sha256',root,'SnapDragon Actions recovery v2',scope,32)).toString('hex')}
}
function writer() {
  if (e.OC_SESSION_KEY) return derive(e.OC_SESSION_KEY)
  const scoped = JSON.parse(readFileSync(e.OC_RUN_KEY))
  if (scoped.scope !== scope.toString()) throw Error()
  return scoped
}
function check(bytes) {
  const json = JSON.parse(bytes)
  if (json.info?.id !== sid || !Array.isArray(json.messages) || !json.messages.length) throw Error()
}
function decrypt(data, offset, key, aad) {
  const dec = createDecipheriv('aes-256-gcm',key,data.subarray(offset,offset+12))
  dec.setAAD(aad)
  dec.setAuthTag(data.subarray(offset+12,offset+28))
  const bytes = gunzipSync(Buffer.concat([dec.update(data.subarray(offset+28)),dec.final()]))
  check(bytes)
  return bytes
}
function open(data, material) {
  const id = data.subarray(4,28).toString()
  if (data.subarray(0,4).toString() !== 'OCS2' || id !== material.id) throw Error()
  return decrypt(data,28,Buffer.from(material.key,'hex'),pack(scope.toString(),sid,id))
}
// CLI 2.x cannot import a 1.x {info,parts} export directly. Preserve the
// original separately. Upgrade the message stream, including actual compaction
// boundaries, without converting historical instructions into new prompts.
function upgrade(data) {
  check(data)
  const {info,messages} = JSON.parse(data)
  if (!messages[0].info?.role) return data
  const history = []
  const summaries = new Map(messages.filter(m => m.info.summary && m.info.time.completed && !m.info.error)
    .map(m => [m.info.parentID,m]))
  const text = m => m.parts.filter(p => p.type === 'text' && !p.ignored && !p.synthetic).map(p=>p.text).join('\n\n')
  for (const m of messages) {
    const {id,time,role} = m.info
    const base = {id,time:{created:time.created}}
    if (role === 'user') {
      const compact = m.parts.find(p => p.type === 'compaction')
      if (compact) {
        const summary = summaries.get(id)
        if (summary) {
          const entry = {...base,type:'compaction',status:'completed',reason:compact.auto?'auto':'manual',summary:text(summary)}
          const start = history.findIndex(msg => msg.id === compact.tail_start_id)
          if (start >= 0) entry.metadata = {recent:history.slice(start).map(msg =>
            msg.type==='user' ? '[User] '+msg.text : '[Assistant] '+(msg.content||[]).map(c=>c.text||'').join(' ')).join('\n')}
          history.push(entry)
        }
        continue
      }
      const original = text(m)
      const owner = original.match(/^You are continuing an existing \/oc task thread[^\n]*\n+CURRENT USER REQUEST \(active instruction\):\n([\s\S]*?)\n+HISTORICAL \/OC CONTEXT /)
      const value = owner ? owner[1] : original
      if (value) history.push({...base,type:'user',text:value})
      continue
    }
    if (role !== 'assistant' || m.info.summary) continue
    const content = []
    for (const part of m.parts) {
      if (part.type === 'text' && !part.ignored && part.text) content.push({type:'text',text:part.text})
      if (part.type !== 'tool') continue
      const s = part.state
      // Keep tool provenance without replaying unbounded media, old commands
      // or interrupted tool calls. The authenticated source retains all parts.
      const result = String(s.output || s.error || s.status)
      const detail = s.time?.compacted || result.length > 4096 ? 'Output available in original export' : result
      content.push({type:'text',text:'[Historical tool '+part.tool+' · '+s.status+' · '+id+'] '+detail})
    }
    if (content.length) history.push({...base,type:'assistant',agent:'build',content,
      model:{id:m.info.modelID||'legacy',providerID:m.info.providerID||'opencode'},
      time:{created:time.created,completed:time.completed||time.created},finish:'stop'})
  }
  if (!history.length) throw Error()
  const upgraded = {info:{id:sid,projectID:info.projectID,agent:'build',title:info.title,
    location:{directory:info.directory||process.cwd()},time:{created:info.time.created,updated:info.time.updated},
    tokens:{input:0,output:0,reasoning:0,cache:{read:0,write:0}},cost:0},messages:history}
  console.log('Adapted v1 session for native import. Messages: '+history.length+', compactions: '+summaries.size)
  return Buffer.from(JSON.stringify(upgraded))
}
function main() {
  if (mode === 'id') return console.log(kid(e.OC_SESSION_KEY))
  if (!repo || !/^[1-9]\d*$/.test(target) || !/^[1-9]\d*$/.test(run)) throw Error()
  if (mode === 'prepare') return save(input,JSON.stringify({...derive(e.OC_SESSION_KEY),scope:scope.toString()}))
  if (!/^ses_[\w-]+$/.test(sid)) throw Error()
  const bytes = readFileSync(input)
  if (mode === 'upgrade') return save(output,upgrade(bytes))
  if (mode === 'seal') {
    check(bytes)
    const {id,key} = writer()
    const iv = randomBytes(12)
    const enc = createCipheriv('aes-256-gcm',Buffer.from(key,'hex'),iv)
    enc.setAAD(pack(scope.toString(),sid,id))
    const body = Buffer.concat([enc.update(gzipSync(bytes,{level:3})), enc.final()])
    const sealed = Buffer.concat([Buffer.from('OCS2'+id),iv,enc.getAuthTag(),body])
    if (!open(sealed,{id,key}).equals(bytes)) throw Error()
    save(output,sealed)
  } else if (mode === 'open' && bytes.subarray(0,4).toString() === 'OCS1') {
    const aad = pack('snapdragon/v1','session',repo,target,run,sid)
    for (const root of [e.OC_SESSION_KEY,e.OC_PREVIOUS_SESSION_KEY,e.OC_LEGACY_SESSION_KEY]) {
      if (!root) continue
      const key = Buffer.from(hkdfSync('sha256',root,'SnapDragon Actions recovery v1',aad,32))
      let data
      try { data = decrypt(bytes,4,key,aad) } catch { continue }
      return save(output,data)
    }
    throw Error()
  } else if (mode === 'open') {
    const id = bytes.subarray(4,28).toString()
    const root = [e.OC_SESSION_KEY,e.OC_PREVIOUS_SESSION_KEY,e.OC_NEXT_SESSION_KEY].find(k => k && kid(k) === id)
    save(output,open(bytes,root ? derive(root) : writer()))
  } else throw Error()
}
try { main() } catch {
  console.error('OpenCode archive failed. Check export, key ID and session identity.')
  process.exitCode = 1
}
