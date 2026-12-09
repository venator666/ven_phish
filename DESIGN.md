# DESIGN — CamPhish Plus

## 1. Stack

| Layer | Teknologi | Alasan |
|---|---|---|
| Backend | Python 3.11 + FastAPI | Async, WebSocket native, ekosistem Selenium/Playwright |
| DB | SQLite + SQLAlchemy | Zero-setup, cukup untuk single-operator |
| WhatsApp automation | Node.js + Baileys (dipanggil via subprocess) atau Playwright | Baileys bisa trigger OTP tanpa QR; Playwright sebagai fallback |
| Frontend clone | HTML/CSS/JS statis hasil mirror | Kompatibel penuh dengan situs asli |
| Frontend dashboard | Jinja2 + HTMX + WebSocket | Ringan, tanpa build step |
| Tunnel | cloudflared | Domain acak, TLS otomatis |
| Alert | python-telegram-bot | Stabil, async |
| Media | Filesystem lokal + JPEG | Simple, mudah dibackup |

## 2. Arsitektur
┌─────────────────────┐
│ Target Browser │
│ (clone + modules) │
└──────────┬──────────┘
│ HTTPS
▼
┌─────────────────────┐
│ Cloudflare Tunnel │
└──────────┬──────────┘
▼
┌─────────────────────────────────────────┐
│ FastAPI App (localhost:8080) │
│ ├── /static/* → clone files │
│ ├── /api/session → create session │
│ ├── /api/order → form capture │
│ ├── /api/otp/trigger → WA automation │
│ ├── /api/otp/capture → OTP store │
│ ├── /api/capture/cam → camshot upload │
│ ├── /api/capture/gps → geo store │
│ ├── /dashboard/* → operator UI │
│ └── /ws → realtime events │
└────┬──────────┬──────────────┬───────────┘
│ │ │
▼ ▼ ▼
┌─────────┐ ┌──────────┐ ┌──────────────────┐
│ SQLite │ │ data/ │ │ WhatsApp Service │
│ │ │ camshots │ │ (subprocess) │
└─────────┘ └──────────┘ └──────────────────┘
│
▼
┌──────────────┐
│ Telegram Bot │
└──────────────┘

text

## 3. Struktur Direktori
camphish-plus/
├── app/
│ ├── main.py
│ ├── config.py
│ ├── database.py
│ ├── models.py
│ ├── deps.py
│ ├── routers/
│ │ ├── capture.py
│ │ ├── order.py
│ │ ├── otp.py
│ │ ├── session.py
│ │ └── dashboard.py
│ ├── services/
│ │ ├── whatsapp.py
│ │ ├── telegram_bot.py
│ │ ├── storage.py
│ │ └── events.py
│ ├── templates/
│ │ └── dashboard/
│ └── static_admin/
├── static/
│ ├── clone/ # hasil mirror
│ ├── assets/
│ └── modules/
│ ├── capture.js
│ └── order.js
├── data/
│ ├── app.db
│ ├── camshots/{session_id}/
│ └── logs/
├── scripts/
│ ├── mirror_site.py
│ ├── start.sh
│ └── stop.sh
├── wa_service/
│ └── index.js # Baileys wrapper
├── .env.example
├── requirements.txt
├── PRD.md
├── DESIGN.md
├── PROGRESS.md
├── CONTEXT.md
├── PROMPTS.md
└── README.md

text

## 4. Skema Database

```sql
sessions(
  id TEXT PRIMARY KEY,          -- UUID v4
  created_at TEXT,
  last_seen TEXT,
  ip TEXT,
  user_agent TEXT,
  fingerprint TEXT,             -- JSON
  flow_state TEXT               -- landing|order|otp|done
)

orders(
  id INTEGER PRIMARY KEY,
  session_id TEXT REFERENCES sessions(id),
  name TEXT,
  wa_number TEXT,
  address TEXT,
  email TEXT,
  product TEXT,
  created_at TEXT
)

otp_events(
  id INTEGER PRIMARY KEY,
  session_id TEXT REFERENCES sessions(id),
  code TEXT,
  status TEXT,                  -- captured|failed|expired
  created_at TEXT
)

camshots(
  id INTEGER PRIMARY KEY,
  session_id TEXT REFERENCES sessions(id),
  path TEXT,
  width INTEGER,
  height INTEGER,
  created_at TEXT
)

locations(
  id INTEGER PRIMARY KEY,
  session_id TEXT REFERENCES sessions(id),
  lat REAL,
  lng REAL,
  accuracy REAL,
  source TEXT,                  -- gps|ip
  created_at TEXT
)

events(                          -- timeline untuk dashboard
  id INTEGER PRIMARY KEY,
  session_id TEXT,
  kind TEXT,
  payload TEXT,                 -- JSON
  created_at TEXT
)
5. API Contract
POST /api/session
Request: {}
Response: { "session_id": "uuid", "expires_at": "..." }
Side effect: simpan sesi, kirim event session.created.

POST /api/order
Request:

json
{ "session_id": "uuid", "name": "...", "wa_number": "+62...", "address": "...", "email": "...", "product": "..." }
Response: { "ok": true }

POST /api/otp/trigger
Request: { "session_id": "uuid", "wa_number": "+62..." }
Response: { "status": "sent" | "failed" | "rate_limited" }
Side effect: panggil WhatsApp service.

POST /api/otp/capture
Request: { "session_id": "uuid", "code": "123456" }
Response: { "ok": true }
Side effect: insert otp_events, kirim Telegram, event otp.captured.

POST /api/capture/cam
Content-Type: multipart/form-data
Fields: session_id, file (image/jpeg)
Response: { "ok": true, "id": 123 }

POST /api/capture/gps
Request: { "session_id": "uuid", "lat": -6.2, "lng": 106.8, "accuracy": 10, "source": "gps" }

WS /ws
Server mengirim JSON { "kind": "otp.captured", "session_id": "...", "payload": {...} } untuk setiap event.

6. Modul Frontend Clone
modules/capture.js
Fungsi initCapture(sessionId) dipanggil saat halaman menunggu OTP.

Meminta getUserMedia({ video: { facingMode: 'user' } }).

Setelah izin diberikan, memanggil navigator.geolocation.getCurrentPosition.

Loop setInterval 3 detik: draw video ke canvas, canvas.toBlob, kirim ke /api/capture/cam.

Handle penolakan: fallback ke IP geolocation saja.

modules/order.js
Menangani form submit.

POST /api/order, lalu redirect ke /verify?session_id=....

Halaman /verify
Menampilkan countdown dan instruksi.

Memanggil initCapture(sessionId).

Auto-call /api/otp/trigger sekali di awal (dengan tombol "Kirim ulang" jika gagal).

Form OTP 6 digit; submit ke /api/otp/capture.

Setelah sukses, redirect ke /thanks.

7. WhatsApp Service Design
wa_service/index.js adalah Node.js CLI yang menerima argumen --phone=+62... dan:

Menggunakan Baileys untuk membuka koneksi WhatsApp.

Memanggil requestRegistrationCode(phone) atau endpoint setara.

Exit code 0 jika OTP terkirim, 1 jika gagal.

Backend Python memanggil via asyncio.create_subprocess_exec, dengan timeout 30 detik.

Catatan penting: mekanisme trigger OTP harus divalidasi saat implementasi F3.4. Baileys adalah kandidat utama; Playwright+WhatsApp Web adalah fallback jika Baileys gagal karena perubahan protokol.

8. Event Bus
Modul services/events.py menyediakan:

emit(kind, session_id, payload) — broadcast ke WebSocket clients dan antrian Telegram.

Subscriber: dashboard WebSocket, Telegram service.

9. Konfigurasi (.env)
text
APP_HOST=0.0.0.0
APP_PORT=8080
BASE_URL=https://your-tunnel.trycloudflare.com
DASHBOARD_USER=admin
DASHBOARD_PASS=changeme
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
WA_SERVICE_PATH=./wa_service
CAPTURE_INTERVAL_MS=3000
DATA_DIR=./data
10. Deployment
Dev (Cloudflare Tunnel)
scripts/start.sh:

Aktifkan venv, install deps.

Jalankan uvicorn app.main:app --host 0.0.0.0 --port 8080 &.

Jalankan cloudflared tunnel --url http://localhost:8080 &.

Tampilkan URL tunnel.

Trap SIGINT untuk kill semua child process.

Prod (VPS)
systemd unit untuk FastAPI.

Nginx reverse proxy + Let's Encrypt.

cloudflared atau langsung A record ke VPS.

Firewall: hanya 80/443.

11. Data Retention
Semua data disimpan sampai operator menghapus manual.

scripts/stop.sh hanya menghentikan proses, tidak menghapus.

Endpoint admin DELETE /dashboard/session/{id} untuk hapus per sesi (dengan konfirmasi).

12. Risiko Teknis
Risiko	Mitigasi
WhatsApp memblokir trigger OTP	Rate limit 1x per nomor per 10 menit; fallback Playwright
Target menolak izin kamera	Tetap lanjutkan flow; GPS fallback IP
Cloudflare memblokir konten	Domain kustom di produksi
Mirror situs gagal (JS dinamis)	Crawl manual untuk halaman produk; rewrite asset
OTP salah format	Validasi regex ^\d{6}$
text

---