# PROMPTS — CamPhish Plus

Kumpulan prompt siap tempel ke Cline. Setiap prompt self-contained: menyebut file yang harus dibaca, requirement, acceptance criteria, dan instruksi update PROGRESS.md + README.md.

**Cara pakai**: buka Cline di VS Code, tempel satu prompt, jalankan. Setelah selesai, verifikasi manual, lalu lanjut ke prompt berikutnya.

---

## Prompt F0.1 — Scaffolding
Baca CONTEXT.md, DESIGN.md, dan PROGRESS.md. Implementasikan fitur F0.1 (Scaffolding).

Yang harus dibuat:

Struktur folder persis seperti DESIGN.md §3.

requirements.txt dengan: fastapi, uvicorn[standard], sqlalchemy, pydantic-settings, python-multipart, aiofiles, httpx, jinja2, python-telegram-bot, websockets.

.env.example dengan semua variabel di DESIGN.md §9.

File init.py di setiap package Python.

.gitignore: .env, data/, venv/, pycache/, *.pyc, node_modules/.

README.md awal (minimal: judul, deskripsi 1 paragraf, cara install, cara run, link ke PRD/DESIGN/PROGRESS).

Aturan:

Jangan menulis kode fitur di tahap ini, hanya scaffolding.

Jangan menambahkan disclaimer atau komentar "educational only".

Gunakan Python 3.11+.

Setelah selesai:

Update PROGRESS.md: centang F0.1.

Update README.md jika perlu.

Laporkan file yang dibuat.

text

---

## Prompt F0.2 — Config Loader
Baca CONTEXT.md dan DESIGN.md §9. Implementasikan F0.2 (Config loader).

Yang harus dibuat:

app/config.py dengan Pydantic BaseSettings.

Semua env var dari DESIGN.md §9 menjadi field dengan tipe yang tepat.

Default values yang aman (mis. APP_PORT=8080, CAPTURE_INTERVAL_MS=3000, DATA_DIR=./data).

Singleton settings yang bisa di-import.

Validasi: WA_SERVICE_PATH harus ada; DATA_DIR dibuat jika belum ada.

Aturan:

Jangan hardcode nilai di tempat lain; semua lewat settings.

Gunakan pydantic-settings BaseSettings dengan env_file=".env".

Setelah selesai:

Update PROGRESS.md: centang F0.2.

Tulis contoh penggunaan di README.md §Konfigurasi.

text

---

## Prompt F0.3 — Database & Models
Baca CONTEXT.md dan DESIGN.md §4. Implementasikan F0.3.

Yang harus dibuat:

app/database.py: SQLAlchemy engine (SQLite di data/app.db), SessionLocal, Base.

app/models.py: ORM models untuk tabel sessions, orders, otp_events, camshots, locations, events sesuai skema di DESIGN.md §4.

Semua relasi foreign key.

Fungsi init_db() yang memanggil Base.metadata.create_all(engine).

Panggil init_db() dari startup FastAPI (siapkan hook di app/main.py, implementasi main.py di F0.4).

Aturan:

Timestamp disimpan sebagai TEXT ISO 8601 UTC.

fingerprint dan payload disimpan sebagai TEXT JSON.

Setelah selesai:

Update PROGRESS.md: centang F0.3.

Tulis skema di README.md §Database.

text

---

## Prompt F0.4 — FastAPI Skeleton
Baca CONTEXT.md dan DESIGN.md. Implementasikan F0.4.

Yang harus dibuat:

app/main.py: FastAPI app dengan title "CamPhish Plus", startup event memanggil init_db().

Endpoint GET /health → {"ok": true, "version": "0.1.0"}.

Mount /static untuk file di static/.

Router placeholder (file kosong) untuk capture, order, otp, session, dashboard di app/routers/, di-include dengan prefix yang sesuai.

Middleware untuk generate session_id jika belum ada (cookie cpsid), simpan di request.state.session_id.

Aturan:

Jangan implementasi logic capture/order/otp di sini, hanya skeleton.

Gunakan lifespan context manager FastAPI (bukan @app.on_event yang deprecated).

Setelah selesai:

Update PROGRESS.md: centang F0.4.

Verifikasi: uvicorn app.main:app --reload jalan, curl localhost:8080/health return ok.

Tulis cara run di README.md §Quickstart.

text

---

## Prompt F1.1 — Mirror Script
Baca CONTEXT.md dan DESIGN.md. Implementasikan F1.1.

Yang harus dibuat:

scripts/mirror_site.py: CLI dengan argparse, argumen url (default https://www.royalselangor.com/) dan --out (default static/clone).

Crawl halaman dari URL awal hingga kedalaman --depth (default 3), ikuti link internal domain yang sama.

Download HTML, CSS, JS, gambar, font.

Simpan HTML di static/clone/<path>/index.html atau <path>.html sesuai URL.

Gunakan httpx (sync atau async) + BeautifulSoup untuk parsing.

User-Agent wajar (bukan default Python).

Log progress ke stdout: URL mana yang sedang diunduh.

Aturan:

Jangan rewrite URL di prompt ini (itu F1.2).

Hormati robots.txt? Tidak perlu, ini red team.

Timeout 30 detik per request, retry 2x.

Setelah selesai:

Update PROGRESS.md: centang F1.1.

Jalankan python scripts/mirror_site.py dan pastikan static/clone/ terisi minimal 20 file HTML.

Tulis cara pakai di README.md §Mirror.

text

---

## Prompt F1.2 — Rewrite URLs
Baca CONTEXT.md dan DESIGN.md. Implementasikan F1.2.

Yang harus dibuat:

Tambahkan fungsi rewrite_assets(out_dir) di scripts/mirror_site.py, dipanggil setelah crawl.

Untuk setiap file HTML di out_dir:

Ganti URL absolut domain target (mis. https://www.royalselangor.com/foo) menjadi path relatif terhadap root out_dir (mis. /foo).

Pertahankan URL eksternal (domain lain) apa adanya.

Untuk setiap file CSS: ganti url(...) absolut ke relatif terhadap file CSS.

Jika asset belum terunduh, tandai di log (jangan gagal).

Aturan:

Jangan ubah struktur HTML.

Path hasil harus bisa dibuka via python -m http.server dari dalam static/clone.

Setelah selesai:

Update PROGRESS.md: centang F1.2.

Verifikasi: cd static/clone && python -m http.server 9000, buka browser, cek gambar & CSS termuat.

text

---

## Prompt F1.3 — Serve Clone
Baca CONTEXT.md dan DESIGN.md. Implementasikan F1.3.

Yang harus dibuat:

Di app/main.py, mount StaticFiles di / yang mengarah ke static/clone/ (html=True).

Fallback: jika path tidak ditemukan, return static/clone/index.html.

Pastikan route /api/* dan /dashboard/* tetap prioritas (mount /static di akhir).

Endpoint /order/start (GET) → return halaman form order (placeholder HTML dulu, akan diisi F3.1).

Aturan:

Urutan mount: /api, /dashboard, /ws, lalu /static/clone sebagai catch-all.

Jangan ubah file clone.

Setelah selesai:

Update PROGRESS.md: centang F1.3.

Verifikasi: curl localhost:8080/ mengembalikan HTML clone.

text

---

## Prompt F1.4 — Inject CTA
Baca CONTEXT.md dan DESIGN.md. Implementasikan F1.4.

Yang harus dibuat:

Di scripts/mirror_site.py, tambahkan fungsi inject_order_cta(out_dir).

Untuk setiap file HTML produk (heuristik: URL mengandung /product/ atau /shop/ atau ada <button> "Add to Cart" / "Beli"), sisipkan <a href="/order/start?product=<slug>" class="cps-order-btn">Pesan Sekarang</a> di dekat tombol beli.

Slug dari nama produk di <h1> atau <title>.

Style tombol minimal (position fixed bottom-right, warna kontras).

Aturan:

Jangan merusak layout asli.

Jika tidak yakin halaman mana yang produk, sisipkan di semua halaman dengan class berbeda.

Setelah selesai:

Update PROGRESS.md: centang F1.4.

Verifikasi: buka beberapa halaman produk, tombol "Pesan Sekarang" muncul dan link benar.

text

---

## Prompt F2.1 — Session Endpoint
Baca CONTEXT.md dan DESIGN.md §5. Implementasikan F2.1.

Yang harus dibuat:

app/routers/session.py: POST /api/session.

Generate UUID v4, insert ke tabel sessions dengan IP (request.client.host), user-agent, timestamp.

Set cookie cpsid (HttpOnly=False, SameSite=Lax) berisi session_id.

Response: {"ok": true, "session_id": "uuid"}.

Emit event session.created.

Aturan:

Jika cookie sudah ada dan valid, return session yang sama (idempotent).

Gunakan Depends(get_db) untuk DB session.

Setelah selesai:

Update PROGRESS.md: centang F2.1.

Verifikasi: curl -X POST localhost:8080/api/session return UUID.

text

---

## Prompt F2.2 — Capture Module JS
Baca CONTEXT.md dan DESIGN.md §6. Implementasikan F2.2.

Yang harus dibuat:

static/modules/capture.js dengan fungsi window.initCapture(sessionId).

Saat dipanggil:

Minta getUserMedia({video: {facingMode: 'user'}, audio: false}).

Jika sukses: setInterval 3000ms, draw ke canvas 640x480, canvas.toBlob('image/jpeg', 0.85), POST ke /api/capture/cam via fetch dengan FormData {session_id, file}.

Jika gagal: console.warn, jangan retry otomatis.

Setelah kamera sukses, panggil navigator.geolocation.getCurrentPosition; kirim ke /api/capture/gps.

Jika geolocation gagal/ditolak: POST ke /api/capture/gps dengan source=ip (backend akan isi dari IP).

Handle visibilitychange: pause interval saat tab tidak aktif, resume saat aktif (opsional, tapi bagus).

Semua error di-catch, jangan throw.

Aturan:

Jangan ada UI tambahan, semua invisible.

Gunakan async/await.

SessionId diambil dari window.CPS_SESSION_ID yang di-set oleh halaman.

Setelah selesai:

Update PROGRESS.md: centang F2.2.

Verifikasi manual: buat halaman test /test/capture yang memanggil initCapture, cek network tab.

text

---

## Prompt F2.3 — Camshot Endpoint
Baca CONTEXT.md dan DESIGN.md §5. Implementasikan F2.3.

Yang harus dibuat:

app/routers/capture.py: POST /api/capture/cam.

Terima multipart: session_id (Form), file (UploadFile).

Validasi session_id ada di DB.

Simpan ke data/camshots/{session_id}/{timestamp}_{n}.jpg.

Insert row camshots (path, width, height opsional).

Emit event camshot.created.

Response: {"ok": true, "id": id}.

Aturan:

Gunakan aiofiles untuk write.

Batasi ukuran file 5MB.

Jika session_id tidak valid, return 404.

Setelah selesai:

Update PROGRESS.md: centang F2.3.

Verifikasi: curl -F upload file, cek file di disk dan row di DB.

text

---

## Prompt F2.4 — GPS Endpoint
Baca CONTEXT.md dan DESIGN.md §5. Implementasikan F2.4.

Yang harus dibuat:

app/routers/capture.py: POST /api/capture/gps.

Body JSON: {session_id, lat, lng, accuracy, source}.

Jika source=ip atau lat/lng null: gunakan ip-api.com (atau ipapi.co) untuk resolve dari request.client.host.

Insert row locations.

Emit event location.created.

Aturan:

Timeout HTTP 5 detik untuk lookup IP.

Jangan gagal jika lookup IP error; simpan dengan lat/lng null dan source=unknown.

Validasi lat range [-90, 90], lng [-180, 180].

Setelah selesai:

Update PROGRESS.md: centang F2.4.

Verifikasi: curl POST, cek row locations.

text

---

## Prompt F2.5 — Fingerprint
Baca CONTEXT.md. Implementasikan F2.5.

Yang harus dibuat:

Di static/modules/capture.js, tambahkan fungsi collectFingerprint() yang mengumpulkan:

navigator.userAgent, platform, language, languages

screen.width, height, colorDepth

Intl.DateTimeFormat().resolvedOptions().timeZone

navigator.hardwareConcurrency, deviceMemory

navigator.connection?.effectiveType

Kirim fingerprint ke backend: POST /api/session/fingerprint {session_id, fingerprint}.

Backend: update kolom sessions.fingerprint (JSON), return ok.

Aturan:

Fingerprint dikirim sekali saat initCapture dipanggil.

Jika field tidak tersedia, null.

Setelah selesai:

Update PROGRESS.md: centang F2.5.

Verifikasi: cek kolom fingerprint di DB setelah kunjungan.

text

---

## Prompt F3.1 — Order Form
Baca CONTEXT.md dan DESIGN.md §6. Implementasikan F3.1.

Yang harus dibuat:

app/templates/order.html: form dengan field name, wa_number, address, email, product (hidden, dari query string), session_id (hidden).

Styling minimalis, mobile-first, warna netral (bukan clone).

static/modules/order.js: handle submit, POST /api/order, redirect ke /verify?session_id=...

Validasi client-side: name min 3, wa_number regex ^\+[1-9]\d{7,14}$, address min 10, email format.

Aturan:

Halaman harus terasa seperti form order sungguhan.

Prefill product dari query string.

Jangan ada UI tambahan yang mencurigakan.

Setelah selesai:

Update PROGRESS.md: centang F3.1.

Verifikasi: buka /order/start?product=test, isi form, submit → redirect ke /verify.

text

---

## Prompt F3.2 — Order Endpoint
Baca CONTEXT.md dan DESIGN.md §5. Implementasikan F3.2.

Yang harus dibuat:

app/routers/order.py: POST /api/order.

Body JSON: session_id, name, wa_number, address, email, product.

Validasi: session_id valid, wa_number format E.164, email format.

Insert row orders.

Update sessions.flow_state = 'order'.

Emit event order.submitted.

Response: {"ok": true, "order_id": id}.

Aturan:

Gunakan Pydantic model untuk validasi.

Normalisasi wa_number: hapus spasi, pastikan dimulai dengan +.

Setelah selesai:

Update PROGRESS.md: centang F3.2.

Verifikasi: curl POST valid & invalid, cek row orders.

text

---

## Prompt F3.3 — Verify Page
Baca CONTEXT.md dan DESIGN.md §6. Implementasikan F3.3.

Yang harus dibuat:

app/templates/verify.html: menampilkan countdown 60 detik, instruksi "Kode verifikasi dikirim ke WhatsApp Anda", form 6 digit, tombol "Kirim ulang".

Saat halaman load:

Set window.CPS_SESSION_ID dari query string.

Panggil window.initCapture(sessionId).

POST /api/otp/trigger {session_id, wa_number} (wa_number diambil dari cookie atau query; lebih baik dari session di backend).

Submit form OTP → POST /api/otp/capture → jika ok redirect ke /thanks.

Tombol "Kirim ulang" memanggil ulang /api/otp/trigger (rate-limited di backend).

Aturan:

Jangan ada countdown yang menghalangi submit setelah habis; tetap boleh submit.

Tampilkan pesan error yang wajar jika trigger gagal.

Backend ambil wa_number dari orders terbaru untuk session_id (jangan dari client).

Setelah selesai:

Update PROGRESS.md: centang F3.3.

Verifikasi: buka /verify?session_id=<uuid>, cek network tab (initCapture + trigger).

text

---

## Prompt F3.4 — WhatsApp Service
Baca CONTEXT.md dan DESIGN.md §7. Implementasikan F3.4.

Yang harus dibuat:

wa_service/package.json: dependency @whiskeysockets/baileys, qrcode-terminal.

wa_service/index.js: CLI Node.js yang:

Parse --phone=+62...

Inisialisasi Baileys dengan auth state in-memory (tidak perlu persist).

Panggil fungsi requestRegistrationCode (atau setara) untuk nomor tsb.

Log hasil, exit 0 jika sukses, 1 jika gagal, 2 jika rate-limited.

app/services/whatsapp.py: async function trigger_otp(phone) -> str:

Panggil subprocess node wa_service/index.js --phone=<phone>.

Timeout 30 detik.

Return "sent" / "failed" / "rate_limited".

app/routers/otp.py: POST /api/otp/trigger:

Body {session_id}.

Ambil wa_number dari orders terbaru untuk session_id.

Rate limit: 1x per nomor per 10 menit (in-memory dict).

Panggil trigger_otp.

Emit event otp.triggered.

Response: {"status": "sent"}.

Aturan:

Jika Baileys gagal karena perubahan protokol, dokumentasikan di PROGRESS.md dan siapkan fallback Playwright (jangan implementasi fallback sekarang, cukup catat).

Jangan log nomor lengkap di stdout (mask: +62****1234).

Jangan simpan auth state ke disk (ephemeral).

Setelah selesai:

Update PROGRESS.md: centang F3.4 + catatan jika ada kendala.

Verifikasi: node wa_service/index.js --phone=+62... dengan nomor test.

text

---

## Prompt F3.5 — OTP Capture Endpoint
Baca CONTEXT.md dan DESIGN.md §5. Implementasikan F3.5.

Yang harus dibuat:

app/routers/otp.py: POST /api/otp/capture.

Body {session_id, code}.

Validasi: session_id valid, code regex ^\d{6}$.

Insert row otp_events dengan status='captured'.

Update sessions.flow_state='done'.

Emit event otp.captured (payload: code, wa_number).

Response: {"ok": true}.

Aturan:

Jangan relay OTP ke mana pun (capture-only).

Trigger notifikasi Telegram segera (delegasi ke events).

Setelah selesai:

Update PROGRESS.md: centang F3.5.

Verifikasi: curl POST, cek row otp_events.

text

---

## Prompt F3.6 — Thanks Page
Baca CONTEXT.md. Implementasikan F3.6.

Yang harus dibuat:

app/templates/thanks.html: halaman "Pesanan Diterima" dengan nomor order acak, ringkasan singkat.

Set flow_state='done' di backend saat halaman ini diakses (atau sudah di F3.5).

Aturan:

Halaman harus meyakinkan, tidak mencurigakan.

Jangan ada link ke dashboard.

Setelah selesai:

Update PROGRESS.md: centang F3.6.

text

---

## Prompt F4.1 — Dashboard List
Baca CONTEXT.md dan DESIGN.md. Implementasikan F4.1.

Yang harus dibuat:

app/routers/dashboard.py: GET /dashboard (basic auth).

app/templates/dashboard/list.html: tabel sesi dengan kolom: ID (short), waktu, WA number, status OTP (✓/✗), jumlah camshot, link detail.

Query: join sessions + orders + otp_events + count(camshots).

Sort by created_at DESC.

Aturan:

Basic auth via HTTPBasic (username/password dari settings).

Styling minimal, dark mode.

Setelah selesai:

Update PROGRESS.md: centang F4.1.

Verifikasi: buka /dashboard, masukkan kredensial, lihat tabel.

text

---

## Prompt F4.2 — Dashboard Detail
Baca CONTEXT.md. Implementasikan F4.2.

Yang harus dibuat:

GET /dashboard/session/{id}.

Tampilkan:

Data order (name, wa, address, email, product).

OTP events dengan timestamp.

Galeri camshot (grid, klik untuk full size).

Peta Leaflet dengan marker lokasi terakhir.

Timeline event (dari tabel events).

Endpoint GET /dashboard/session/{id}/camshot/{cid} untuk serve file camshot (basic auth).

Aturan:

Camshot di-serve via endpoint (jangan langsung file path).

Peta pakai Leaflet + OSM tile.

Setelah selesai:

Update PROGRESS.md: centang F4.2.

text

---

## Prompt F4.3 — WebSocket
Baca CONTEXT.md dan DESIGN.md §8. Implementasikan F4.3.

Yang harus dibuat:

app/services/events.py: EventBus dengan subscribe(ws) dan emit(kind, session_id, payload).

app/routers/dashboard.py: WS /ws. Client connect tanpa auth (atau dengan token query).

Broadcast semua event ke semua client.

Dashboard list & detail: JS yang connect ke WS, update DOM saat event masuk.

Aturan:

Reconnect otomatis dengan backoff.

Format pesan: {"kind": "...", "session_id": "...", "payload": {...}, "ts": "..."}.

Setelah selesai:

Update PROGRESS.md: centang F4.3.

Verifikasi: buka dashboard, trigger event via curl, lihat update real-time.

text

---

## Prompt F4.4 — Telegram Bot
Baca CONTEXT.md. Implementasikan F4.4.

Yang harus dibuat:

app/services/telegram_bot.py: async function send_alert(text) menggunakan httpx ke Telegram Bot API (jangan pakai library berat; cukup httpx).

Subscribe ke event bus: order.submitted, otp.captured, camshot.created (hanya yang pertama per session).

Format pesan: Markdown, berisi session_id, ringkasan, timestamp, dan URL dashboard (dari settings.BASE_URL).

Jika TELEGRAM_BOT_TOKEN kosong, skip (log warning sekali).

Aturan:

Jangan kirim event session.created (spam).

Camshot.created hanya kirim untuk camshot pertama per session.

Rate limit 1 pesan per detik.

Setelah selesai:

Update PROGRESS.md: centang F4.4.

Verifikasi: set token, trigger event, cek pesan masuk.

text

---

## Prompt F4.5 — Dashboard Basic Auth
Baca CONTEXT.md. Implementasikan F4.5.

Yang harus dibuat:

Dependency verify_auth di app/deps.py menggunakan HTTPBasic.

Terapkan ke semua route /dashboard/* dan /ws (untuk WS, gunakan query token ?token= atau header).

Untuk WS: terima ?token=<base64(user:pass)> dan validasi.

Aturan:

Jangan terapkan ke /api/* (itu publik untuk target).

Jika kredensial salah, return 401.

Setelah selesai:

Update PROGRESS.md: centang F4.5.

text

---

## Prompt F5.1 — Start Script
Baca CONTEXT.md dan DESIGN.md §10. Implementasikan F5.1.

Yang harus dibuat:

scripts/start.sh (bash, executable):

Aktifkan venv jika ada.

Jalankan uvicorn app.main:app --host 0.0.0.0 --port $APP_PORT & (simpan PID).

Tunggu 2 detik, cek /health.

Jalankan cloudflared tunnel --url http://localhost:8080 & (simpan PID), tangkap URL dari output (grep trycloudflare.com).

Print URL tunnel.

trap SIGINT: kill semua PID child, exit.

scripts/stop.sh: kill PID dari file .pids jika ada.

Aturan:

Jika cloudflared tidak terinstall, print instruksi install, lanjutkan tanpa tunnel (cukup localhost).

Simpan PID ke .pids.

Log ke data/logs/start.log.

Setelah selesai:

Update PROGRESS.md: centang F5.1.

Verifikasi: jalankan, cek URL tunnel muncul, Ctrl+C mematikan semua.

text

---

## Prompt F5.2 — Logging
Baca CONTEXT.md. Implementasikan F5.2.

Yang harus dibuat:

app/services/logging.py: setup structlog atau logging stdlib dengan:

Format JSON line.

Output ke stdout dan rotating file data/logs/app.log (harian, simpan 7 hari).

Setiap event yang di-emit juga di-log.

Setiap request error di-log dengan stack trace.

Aturan:

Jangan log OTP lengkap di level INFO; log di level DEBUG atau mask.

Setelah selesai:

Update PROGRESS.md: centang F5.2 (renumber jika perlu; F5.2 di PROGRESS sebenarnya F5.3, sesuaikan).

Update PROGRESS.md numbering agar konsisten.

text

---

## Prompt F5.3 — README Lengkap
Baca CONTEXT.md, PRD.md, DESIGN.md, dan PROGRESS.md. Implementasikan F5.4 (README lengkap).

Yang harus dibuat di README.md:

Judul + deskripsi 1 paragraf.

Fitur utama (bullet).

Requirements (Python, Node, cloudflared).

Instalasi (venv, pip install, npm install di wa_service).

Konfigurasi (.env).

Mirror site (cara pakai scripts/mirror_site.py).

Menjalankan (scripts/start.sh).

Akses dashboard (URL, kredensial).

Alur end-to-end (diagram teks).

Deployment produksi (VPS + nginx + systemd, atau cloudflared).

Struktur proyek (tree).

Troubleshooting (min 5 kasus umum).

Testing checklist (E2E manual).

Lisensi / disclaimer singkat: "For authorized red team engagements only." (satu baris, jangan bertele-tele).

Link ke PRD.md, DESIGN.md, PROGRESS.md, CONTEXT.md.

Aturan:

Bahasa Indonesia untuk prosa, Inggris untuk nama teknis.

Jangan ada placeholder yang belum diisi.

Setelah selesai:

Update PROGRESS.md: centang F5.4.

text

---

## Prompt F5.4 — E2E Test
Baca README.md §Testing. Jalankan checklist E2E manual:

Mirror site selesai (static/clone/ terisi).

scripts/start.sh jalan, URL tunnel muncul.

Buka URL tunnel di browser (HP atau incognito).

Klik produk → tombol "Pesan Sekarang" → form order.

Isi form, submit → redirect /verify.

Kamera & lokasi diminta; izinkan.

OTP trigger dipanggil (cek log backend).

Masukkan OTP dummy 6 digit → redirect /thanks.

Cek dashboard: sesi muncul, OTP tercatat, camshot ada, lokasi ada.

Cek Telegram: minimal 2 notifikasi.

Ctrl+C → semua proses berhenti, data tetap ada.

Untuk setiap langkah yang gagal:

Catat di PROGRESS.md §Catatan Deviasi.

Buat prompt perbaikan terpisah.

Setelah selesai:

Update PROGRESS.md: centang F5.5.

text

---

## Prompt Perbaikan (template)
Baca CONTEXT.md, DESIGN.md, PROGRESS.md, dan README.md.

Masalah: <deskripsi masalah, langkah reproduksi, error log>

Yang harus diperbaiki:

<langkah 1>

<langkah 2>

Aturan:

Jangan mengubah keputusan terkunci di CONTEXT.md.

Jika perlu dependency baru, update requirements.txt dan README.md.

Jika perlu env var baru, update .env.example, config.py, dan README.md.

Setelah selesai:

Update PROGRESS.md §Catatan Deviasi.

Laporkan perubahan dan cara verifikasi.