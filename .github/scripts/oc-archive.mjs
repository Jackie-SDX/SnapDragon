// Only sealed bytes leave the runner. Bind a session to its thread, run and ID.
// The worker gets a key for this particular restore, never the dedicated master.
import { createCipheriv, createDecipheriv, hkdfSync, randomBytes } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { gzipSync, gunzipSync } from 'node:zlib'

const [mode, input, output] = process.argv.slice(2)
const e = process.env
const purpose = e.OC_ARCHIVE_PURPOSE || 'session'
const id = e.OC_NATIVE_SESSION_ID
const run = e.OC_NATIVE_SESSION_RUN_ID
const context = Buffer.from(JSON.stringify(['snapdragon/v1', purpose, e.GITHUB_REPOSITORY, e.TARGET_NUMBER, run, id]))
const save = (file, bytes) => writeFileSync(file, bytes, {mode: 0o600, flag: 'wx'})
const derive = secret => Buffer.from(hkdfSync('sha256', secret, 'SnapDragon Actions recovery v1', context, 32))
const keys = () => [...new Set([e.OC_SESSION_KEY, e.NVIDIA_API_KEY, e.OC_PREVIOUS_SESSION_KEY]
  .filter(k => k && k.length >= 24))].map(derive)
const magic = Buffer.from('OCS1')
function check(data) {
  if (purpose === 'session') {
    const json = JSON.parse(data)
    if (json.info?.id !== id || !Array.isArray(json.messages) || !json.messages.length) throw Error()
  }
}
function open(data, key) {
  if (!data.subarray(0, 4).equals(magic)) throw Error()
  const dec = createDecipheriv('aes-256-gcm', key, data.subarray(4, 16))
  dec.setAAD(context)
  dec.setAuthTag(data.subarray(16, 32))
  return gunzipSync(Buffer.concat([dec.update(data.subarray(32)), dec.final()]))
}

try {
  if (!e.GITHUB_REPOSITORY || !/^[1-9]\d*$/.test(e.TARGET_NUMBER) ||
      !/^[1-9]\d*$/.test(run) || !/^ses_[\w-]+$/.test(id)) throw Error()
  if (mode === 'prepare') {
    const material = keys()
    if (!material.length) throw Error()
    save(input, Buffer.concat(material))
  } else if (mode === 'seal') {
    const data = readFileSync(input)
    check(data)
    const key = keys()[0]
    const iv = randomBytes(12)
    const enc = createCipheriv('aes-256-gcm', key, iv)
    enc.setAAD(context)
    const body = Buffer.concat([enc.update(gzipSync(data)), enc.final()])
    const archive = Buffer.concat([magic, iv, enc.getAuthTag(), body])
    if (!open(archive, key).equals(data)) throw Error()
    save(output, archive)
  } else if (mode === 'open') {
    const data = readFileSync(input)
    const material = readFileSync(e.OC_RESTORE_KEYS)
    let plain
    for (let i = 0; i < material.length; i += 32) {
      try { plain = open(data, material.subarray(i, i+32)); break } catch { /* next rotation key */ }
    }
    if (!plain) throw Error()
    check(plain)
    save(output, plain)
  } else if (mode === 'legacy') {
    const data = readFileSync(input)
    check(data)
    save(output, data)
  } else throw Error()
} catch {
  console.error('OpenCode archive operation failed. Check the session identity, export and recovery key.')
  process.exitCode = 1
}
