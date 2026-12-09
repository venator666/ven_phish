import makeWASocket, { initAuthCreds, Browsers, fetchLatestBaileysVersion } from '@whiskeysockets/baileys'

const args = process.argv.slice(2)
const phoneArg = args.find(a => a.startsWith('--phone='))
if (!phoneArg) {
  console.error('usage: node index.js --phone=+62...')
  process.exit(1)
}
const phone = phoneArg.split('=')[1].replace(/[^\d]/g, '')
if (phone.length < 8) {
  console.error('invalid phone number')
  process.exit(1)
}
const mask = (p) => `${p.slice(0, 4)}****${p.slice(-4)}`

// Exit codes consumed by app/services/whatsapp.py
//   0 = sent (pairing code requested)
//   1 = failed
//   2 = rate limited
const EXIT_OK = 0
const EXIT_FAIL = 1
const EXIT_RATE_LIMITED = 2

// WhatsApp Web rejects the connection handshake with a bare "405" when the
// client advertises an outdated WA version. The default version baked into
// Baileys goes stale within days, so we always fetch the live one and only
// fall back to the bundled default on network errors.
let version
try {
  const fetched = await fetchLatestBaileysVersion()
  version = fetched.version
  console.error(`[wa] using WA version ${version.join('.')} (latest=${fetched.isLatest})`)
} catch (e) {
  console.error(`[wa] cannot fetch latest WA version, using bundled default: ${e?.message || e}`)
}

// Auth state in-memory: nothing touches disk (ephemeral).
const keys = {
  get: async () => ({}),
  set: async () => {},
}

let soket
let done = false
const finish = (code, msg) => {
  if (done) return
  done = true
  if (msg) console.error(msg)
  try { soket?.end?.() } catch { /* already closed */ }
  process.exit(code)
}

soket = makeWASocket({
  version,
  auth: { creds: initAuthCreds(), keys },
  printQRInTerminal: false,
  browser: Browsers.ubuntu('Chrome'),
  connectTimeoutMs: 20000,
})

let pairingRequested = false
soket.ev.on('connection.update', async (update) => {
  const { qr, connection, lastDisconnect } = update
  if (qr && !pairingRequested) {
    pairingRequested = true
    try {
      // Baileys exposes pairing codes, not SMS registration codes.
      const code = await soket.requestPairingCode(phone)
      finish(EXIT_OK, `[wa] pairing code requested for ${mask(phone)}: ${code}`)
    } catch (e) {
      const msg = String(e?.message || e)
      const rl = /rate|429|too many|limit/i.test(msg)
      finish(rl ? EXIT_RATE_LIMITED : EXIT_FAIL, `[wa] pairing failed for ${mask(phone)}: ${msg}`)
    }
  }
  if (connection === 'close') {
    const sc = lastDisconnect?.error?.output?.statusCode
    const data = lastDisconnect?.error?.data
    const msg = String(lastDisconnect?.error?.message || 'unknown')
    const rl = /rate|429|too many|limit/i.test(msg)
    finish(
      rl ? EXIT_RATE_LIMITED : EXIT_FAIL,
      `[wa] connection closed (${sc}) for ${mask(phone)}: ${msg}${data ? ' ' + JSON.stringify(data) : ''}`
    )
  }
})

setTimeout(() => finish(EXIT_FAIL, `[wa] timeout for ${mask(phone)}`), 25000)
