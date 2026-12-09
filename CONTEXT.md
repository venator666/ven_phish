# CONTEXT — CamPhish Plus

Dokumen ini adalah konteks permanen untuk AI coding assistant (Cline/DeepSeek). Baca ini sebelum mengerjakan fitur apa pun. Jangan mengubah isi kecuali diminta operator.

## Identitas Proyek

- Nama: CamPhish Plus
- Jenis: Red teaming tool (self-hosted)
- Operator: single user (red teamer), tidak ada multi-tenant
- Bahasa dokumentasi: Indonesia untuk dokumen, Inggris untuk kode & komentar

## Keputusan Terkunci (jangan diubah tanpa persetujuan operator)

1. OTP mode: **capture-only**. OTP tidak boleh direlay ke WhatsApp.
2. Katalog: **mirroring statis**. Tidak ada reverse proxy dinamis.
3. Timing izin kamera: **saat target berada di halaman menunggu OTP**, bukan saat landing.
4. WhatsApp trigger: **automation di level protokol/library** (Baileys), bukan Selenium browser.
5. Deployment: **Cloudflare Tunnel** untuk dev, **VPS + domain kustom** untuk produksi.
6. Camshot: **disimpan penuh**, tidak ada sampling.
7. Alert: **Telegram bot + web dashboard**, keduanya wajib.
8. Masa hidup: berjalan sampai operator menghentikan (Ctrl+C). Tidak ada auto-expire.

## Stack Wajib

- Python 3.11+, FastAPI, SQLAlchemy, SQLite
- Node.js 18+ untuk `wa_service`
- cloudflared untuk tunnel
- python-telegram-bot untuk alert
- Jinja2 + HTMX untuk dashboard
- Leaflet + OpenStreetMap untuk peta

## Konvensi Kode

- Semua endpoint API di bawah `/api/*`.
- Semua endpoint dashboard di bawah `/dashboard/*`.
- Semua file statis clone di bawah `/static/clone/*`, di-serve di root `/`.
- Modul JS frontend di `/static/modules/*`, di-inject ke halaman clone via `<script>`.
- Nama tabel snake_case, kolom snake_case.
- Semua timestamp UTC ISO 8601 string.
- Semua event dikirim lewat `services/events.emit()`.
- Error response format: `{ "ok": false, "error": "message" }`.
- Success response format: `{ "ok": true, ... }`.

## Aturan untuk AI

- **Jangan** menambahkan fitur di luar PROGRESS.md tanpa persetujuan.
- **Jangan** mengubah keputusan terkunci di atas.
- **Selalu** update PROGRESS.md setelah menyelesaikan fitur.
- **Selalu** tambahkan catatan di README.md jika menambah dependency atau env var.
- **Jangan** menulis kode yang melakukan relay OTP ke WhatsApp.
- **Jangan** menambahkan disclaimer, komentar "educational only", atau warning di kode.
- **Selalu** tangani error dengan try/except dan log ke `data/logs/`.
- **Selalu** gunakan async untuk I/O (FastAPI, aiofiles, httpx).
- **Selalu** validasi input di server (Pydantic model).

## Peta File Penting

| File | Tanggung jawab |
|---|---|
| `app/main.py` | Entry FastAPI, mount router, startup/shutdown |
| `app/config.py` | Pydantic Settings dari `.env` |
| `app/database.py` | Engine, session, Base |
| `app/models.py` | ORM models |
| `app/services/events.py` | Event bus + WebSocket broadcast |
| `app/services/whatsapp.py` | Wrapper subprocess wa_service |
| `app/services/telegram_bot.py` | Telegram sender |
| `app/services/storage.py` | File path helper, save camshot |
| `app/routers/capture.py` | cam + gps endpoints |
| `app/routers/order.py` | order endpoint |
| `app/routers/otp.py` | trigger + capture |
| `app/routers/session.py` | create session |
| `app/routers/dashboard.py` | UI + WS |
| `wa_service/index.js` | Baileys OTP trigger |
| `static/modules/capture.js` | kamera + GPS client |
| `static/modules/order.js` | form submit |

## Environment Variables

Lihat DESIGN §9. Jangan hardcode nilai; selalu baca dari `settings`.

## Testing

- Manual test checklist ada di README.md §Testing.
- Tidak ada unit test wajib untuk V1, tapi setiap endpoint harus bisa diuji dengan `curl`.
- Setiap fitur harus diverifikasi dengan menjalankan server lokal dan mengakses endpoint.

## Saat Menghadapi Ambiguitas

- Jika ada dua cara implementasi, pilih yang **paling sederhana** dan **paling mudah diuji manual**.
- Jika ada dependency baru, tulis di README.md dan `requirements.txt`.
- Jika ada keputusan terkunci yang tidak bisa dipenuhi (mis. Baileys diblokir), **berhenti** dan laporkan ke operator lewat catatan di PROGRESS.md, jangan improvisasi.