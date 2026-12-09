import * as B from '@whiskeysockets/baileys'
const names = Object.keys(B).sort()
console.log('HAS_fetchLatestBaileysVersion:', typeof B.fetchLatestBaileysVersion)
console.log('HAS_useMultiFileAuthState:', typeof B.useMultiFileAuthState)
console.log('HAS_makeCacheableSignalKeyStore:', typeof B.makeCacheableSignalKeyStore)
console.log('HAS_Browsers:', typeof B.Browsers)
console.log('Browsers keys:', Object.keys(B.Browsers || {}).join(','))
console.log('default export type:', typeof B.default)
if (typeof B.fetchLatestBaileysVersion === 'function') {
  const v = await B.fetchLatestBaileysVersion()
  console.log('LATEST:', JSON.stringify(v))
}