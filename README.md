# VenPhish

Red teaming tool untuk menguji ketahanan alur verifikasi order e-commerce terhadap phishing dan OTP capture. Menggabungkan clone katalog statis, capture camshot & GPS, capture OTP WhatsApp (capture-only), dashboard real-time, dan notifikasi Telegram.

> For authorized red team engagements only. Operator bertanggung jawab penuh atas scope dan legalitas penggunaan.

## Fitur

- Clone statis situs target (mirroring penuh: HTML, CSS, JS, gambar).
- Alur order palsu dengan form data korban.
- Trigger OTP WhatsApp via otomasi (Baileys pairing code).
- Capture OTP 6 digit secara pasif (capture-only, tidak direlay).
- Capture camshot depan secara periodik + GPS + device fingerprint.
- Dashboard real-time (WebSocket) dengan galeri camshot dan peta Leaflet.
- Link spear bertoken (`/s/<token>`) untuk verifikasi nomor WA target: bisa dicabut, kedaluwarsa, dan single-use.
- Dua instance dari satu codebase: publik (tunnel) dan admin (loopback `1337`, dashboard).
- Notifikasi Telegram untuk event penting (`session.created`, `order.submitted`, `otp.captured`, camshot pertama, `spear.verified`, `spear.failed`).
- Cloudflare Tunnel untuk dev; VPS + domain kustom untuk produksi.

## Requirements

- Python 3.11+
- Node.js 18+
- cloudflared (opsional, untuk tunnel):
  - Linux: `apt install cloudflared` / `brew install cloudflared` (macOS)
  - Windows: `winget install Cloudflare.cloudflared` atau `choco install cloudflared` / `scoop install cloudflared`
- Pillow (opsional): mengisi dimensi camshot; tanpa ini kolom `width`/`height` di database NULL
- OS: Linux/macOS/Windows. `scripts/*.sh` hanya Linux/macOS; Windows gunakan perintah native di bawah.

## Instalasi

### Linux / macOS

```bash
git clone https://github.com/venator666/ven_phish.git
cd ven_phish

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cd wa_service && npm install && cd ..

cp .env.example .env
# edit .env
```

### Windows (cmd)

```bat
git clone https://github.com/venator666/ven_phish.git
cd ven_phish

python -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt

cd wa_service && npm install && cd ..

copy .env.example .env
rem edit .env (pakai notepad .env)
```

### Windows (PowerShell)

```powershell
git clone https://github.com/venator666/ven_phish.git
cd ven_phish

python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

cd wa_service; npm install; cd ..

Copy-Item .env.example .env
# edit .env (pakai notepad .env)
```

> **Catatan Windows**: Di cmd gunakan `venv\Scripts\activate.bat`, di PowerShell gunakan `.\venv\Scripts\Activate.ps1`. Jangan pakai `source` (bash) atau `python3` (tidak ada alias `python3` di Windows — gunakan `python` atau `py -3.11`).

Tunnel tetap jalan di Windows: `winget install Cloudflare.cloudflared`, lalu `cloudflared tunnel --url http://localhost:8080` di terminal terpisah.

## Konfigurasi

Semua variabel dibaca dari `.env` di root proyek (lihat `.env.example`); default ada di `app/config.py`.

| Variabel | Default | Deskripsi |
|---|---|---|
| `APP_HOST` / `APP_PORT` | `0.0.0.0` / `8080` | Bind instance **publik** (yang diekspos tunnel). Dibaca `scripts/start.sh`. |
| `ADMIN_HOST` / `ADMIN_PORT` | `127.0.0.1` / `1337` | Bind instance **admin** (dashboard, `/ws`, `/data`). Jangan pernah diekspos ke tunnel. |
| `BASE_URL` | `http://localhost:8080` | URL publik (tunnel/domain). Fallback untuk link spear kalau `PUBLIC_BASE_URL` kosong. Tidak diubah otomatis oleh `start.sh`. |
| `PUBLIC_BASE_URL` | kosong | URL publik yang dipakai di link spear (`/s/<token>`). Kosong = pakai `BASE_URL`. |
| `ADMIN_BASE_URL` | `http://127.0.0.1:1337` | URL dashboard untuk link di pesan Telegram. |
| `DASHBOARD_USER` / `DASHBOARD_PASS` | `admin` / `changeme` | Basic auth dashboard dan token WebSocket. Ganti sebelum dipakai. |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | kosong | Alert Telegram. Kosong = nonaktif. |
| `WA_SERVICE_PATH` | `./wa_service` | Lokasi `index.js` (Baileys) untuk trigger OTP. |
| `CAPTURE_INTERVAL_MS` | `3000` | Interval snapshot kamera di `/verify`. |
| `DATA_DIR` | `./data` | `app.db`, `camshots/`, `logs/` dibuat otomatis di sini. |
| `SPEAR_TTL_HOURS` | `72` | Umur default link spear. |

## Mirror Situs

**Linux / macOS / Windows (cmd & PowerShell):** perintah yang sama di semua OS (Python). Hanya perbedaan separator path — Windows boleh pakai `\`, tapi `/` juga diterima Python.

```bash
python scripts/mirror_site.py https://www.royalselangor.com/ --out static/clone --depth 3
```

Verifikasi hasil (semua OS):
```bash
cd static/clone && python -m http.server 9000
```

Opsi mirror:

| Flag | Fungsi |
|---|---|
| `--depth N` | Kedalaman crawl (default 3) |
| `--concurrency N` | Request paralel (default 6) |
| `--max-pages N` | Batas halaman (0 = tanpa batas) |
| `--assets-only` | Unduh asset dari manifest tanpa crawl ulang |
| `--post-only` | Lewati crawl, hanya rewrite URL + injeksi CTA |
| `--skip-rewrite` / `--skip-cta` | Matikan tahap tertentu |

Pipeline: crawl halaman -> unduh asset -> rewrite URL absolut ke relatif -> sisipkan CTA "Pesan Sekarang". State di `static/clone/.mirror_manifest.json`; crawl bisa dilanjutkan (resume) dengan menjalankan ulang perintah yang sama.

## Menjalankan

### Linux / macOS

```bash
bash scripts/start.sh
```

Script menyalakan dua uvicorn (publik `:8080`, admin `:1337`) + cloudflared (jika terpasang), menyimpan PID di `.pids/`, log di `data/logs/`. URL tunnel Cloudflare ditampilkan saat tersedia. Ctrl+C mematikan semua child process.

Stop tanpa Ctrl+C:

```bash
bash scripts/stop.sh
```

### Windows (cmd)

`scripts/*.sh` tidak jalan di cmd. Dua instance = dua terminal:

```bat
venv\Scripts\activate.bat
rem terminal 1: publik (yang diekspos tunnel)
uvicorn app.main:public_app --host 0.0.0.0 --port 8080
```

```bat
venv\Scripts\activate.bat
rem terminal 2: admin (dashboard)
uvicorn app.main:app --host 127.0.0.1 --port 1337
```

Tunnel (opsional, terminal lain):
```bat
cloudflared tunnel --url http://localhost:8080
```

### Windows (PowerShell)

```powershell
.\venv\Scripts\Activate.ps1
uvicorn app.main:public_app --host 0.0.0.0 --port 8080   # terminal 1: publik
```

```powershell
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 1337         # terminal 2: admin
```

Tunnel (opsional, terminal lain):
```powershell
cloudflared tunnel --url http://localhost:8080
```

### Dua Instance

| Instance | Perintah | Port | Isi |
|---|---|---|---|
| Publik | `uvicorn app.main:public_app` | `8080` (tunnel) | clone, order, OTP, capture, `/s/<token>` |
| Admin | `uvicorn app.main:app` | `1337` (loopback) | dashboard, `/ws`, `/data`, `/api/spear` admin; `/` redirect ke `/dashboard` |

Hanya port publik yang boleh di-tunnel. Instance admin tidak menyajikan clone: `http://127.0.0.1:1337/` langsung redirect ke `/dashboard` (lalu ke login jika belum auth). Dashboard: http://127.0.0.1:1337/dashboard (login form UI, kredensial dari `.env`). WebSocket real-time: `ws://127.0.0.1:1337/ws?token=<base64(user:pass)>` (token juga bisa diambil dari `GET /dashboard/ws-token` setelah login). Hapus satu sesi beserta seluruh datanya: `DELETE /dashboard/session/{id}?confirm=true`.

## Alur End-to-End (Operator Runbook)

### 1. Siapkan target clone (sekali)

```bash
python scripts/mirror_site.py https://www.target.com/ --out static/clone --depth 3
```

Cukup dijalankan **sekali** per target. Tidak perlu diulang setiap start server — hasil crawl tersimpan permanen di `static/clone/` dan manifest `.mirror_manifest.json`.

Jalankan lagi hanya jika:

- Ganti situs target.
- Banyak halaman/aset 404 (`python scripts/check_assets.py` untuk cek).
- Situs target berubah struktur.

Perintah lanjutan tanpa crawl ulang:

```bash
# unduh ulang aset yang masih hilang (pakai manifest yang ada)
python scripts/mirror_site.py https://www.target.com/ --assets-only

# rewrite URL + inject CTA saja
python scripts/mirror_site.py https://www.target.com/ --post-only
```

Verifikasi cepat aset clone (CSS/JS/gambar) sebelum kirim link:

```bash
python scripts/check_assets.py
```

Output `hilang: 0` berarti semua referensi `/static/...` dan `/media/...` ada di disk.

### 2. Jalankan server

- **Lokal (dev)**: `bash scripts/start.sh` (dua instance sekaligus), atau manual di dua terminal:
  ```bash
  uvicorn app.main:public_app --host 0.0.0.0 --port 8080   # publik
  uvicorn app.main:app --host 127.0.0.1 --port 1337         # admin
  ```
- **VPS**: dua systemd service (lihat Deployment Jalur 3).

### 3. Dapatkan URL publik (HTTPS wajib untuk kamera)

- **Lokal**: `cloudflared tunnel --url http://localhost:8080` → URL `https://<random>.trycloudflare.com`. Set `PUBLIC_BASE_URL` (atau `BASE_URL`) di `.env` ke URL ini, restart server.
- **VPS**: domain sendiri via Nginx+Let's Encrypt.

### 4. Link untuk korban

Korban cukup buka **URL publik root**:

```
https://<domain-atau-tunnel>/
```

Yang terjadi otomatis:

1. `boot.js` (di-inject ke setiap halaman clone) memanggil `POST /api/session` → membuat 1 sesi per kunjungan, cookie `cpsid` diset, `session.created` dikirim ke Telegram.
2. Korban browse katalog clone, klik produk → tombol **"Pesan Sekarang"** (`cps-order-btn`) otomatis membawa `session_id`.
3. Form order di `/order/start?product=<slug>&session_id=<id>` → submit → `POST /api/order` → redirect `/verify?session_id=<id>`.
4. Di `/verify`: `initCapture()` minta izin kamera & GPS, mulai snapshot tiap `CAPTURE_INTERVAL_MS`, trigger OTP WhatsApp ke nomor korban.
5. Korban masukkan kode 6 digit → `POST /api/otp/capture` → redirect `/thanks`. Flow state = `done`.

Alternatif: kirim link langsung ke produk spesifik:

```
https://<domain>/sg/koi-plaque.html
```

boot.js tetap membuat sesi; tombol CTA tetap membawa `session_id`.

### 5. Pantau di dashboard

Buka di browser operator (instance admin, bukan lewat tunnel):

```
http://127.0.0.1:1337/dashboard
```

Kalau server di VPS: `ssh -L 1337:127.0.0.1:1337 user@vps`, lalu buka URL di atas. Login dengan form UI (username/password dari `.env`: `DASHBOARD_USER` / `DASHBOARD_PASS`).

Halaman `/dashboard` = list semua sesi (kolom: ID, waktu, IP, WA, OTP, flow, jumlah camshot). Klik **View** → detail: info sesi, order, OTP, lokasi (peta Leaflet), galeri camshot, event live (WebSocket).

Hapus sesi beserta datanya:

```
DELETE /dashboard/session/{id}?confirm=true   (atau via curl dengan basic auth)
```

### 6. Alert Telegram

Otomatis untuk `session.created`, `order.submitted`, `otp.captured`, camshot pertama, serta `spear.verified` / `spear.failed`. Pastikan `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` diisi dan bot sudah di-start oleh user.

### Perbedaan lokal vs VPS

| Aspek | Lokal (dev) | VPS (prod) |
|---|---|---|
| Server | dua uvicorn (`public_app` :8080 + `app` :1337) / `start.sh` | systemd service (publik `127.0.0.1:8080`, admin `127.0.0.1:1337`) |
| HTTPS | Cloudflare Quick/Named Tunnel | Nginx + Let's Encrypt |
| URL | random `trycloudflare.com` (berganti tiap restart) | domain tetap |
| Proses | Ctrl+C / `stop.sh` | `systemctl restart venphish` |
| Data | `./data/` | `/opt/ven_phish/data/` (backup rutin) |

## Testing

Unit test (stdlib `unittest`, tanpa dependency tambahan):

```bash
python -m unittest tests.test_phase2 tests.test_phase3 tests.test_phase4 tests.test_phase5 tests.test_phase6 tests.test_phase7
```

E2E smoke check (butuh server berjalan + `.env` terisi):

**Linux / macOS:**
```bash
bash scripts/start.sh       # terminal 1
python scripts/e2e_check.py # terminal 2
```

**Windows (cmd):**
```bat
venv\Scripts\activate.bat
uvicorn app.main:public_app --host 0.0.0.0 --port 8080   rem terminal 1
uvicorn app.main:app --host 127.0.0.1 --port 1337         rem terminal 2
python scripts\e2e_check.py                              rem terminal 3
```

**Windows (PowerShell):**
```powershell
.\venv\Scripts\Activate.ps1
uvicorn app.main:public_app --host 0.0.0.0 --port 8080   # terminal 1
uvicorn app.main:app --host 127.0.0.1 --port 1337         # terminal 2
python scripts\e2e_check.py                              # terminal 3
```

`e2e_check.py` memverifikasi: health, clone serving, auth dashboard, alur session -> order -> GPS -> camshot -> OTP, render dashboard, dan kirim alert Telegram sungguhan.

Checklist manual E2E:

- [ ] Mirror site selesai
- [ ] Dua instance jalan (publik 8080 + admin 1337, via `start.sh` atau manual), URL tunnel muncul
- [ ] Buka URL publik di incognito/HP
- [ ] Buka `http://127.0.0.1:1337/dashboard` di browser operator
- [ ] Klik produk -> tombol "Pesan Sekarang"
- [ ] Isi form -> redirect `/verify`
- [ ] Izin kamera & lokasi muncul, izinkan
- [ ] OTP trigger terpanggil (cek log)
- [ ] Masukkan OTP dummy -> redirect `/thanks`
- [ ] Dashboard menampilkan sesi + OTP + camshot + lokasi
- [ ] Telegram menerima notifikasi
- [ ] Ctrl+C / tutup terminal menghentikan semua proses

## Deployment

Tiga jalur, dari yang paling cepat sampai permanen. Semua butuh HTTPS karena `getUserMedia` (kamera) hanya jalan di secure context.

### Jalur 1 — Local dev + Cloudflare Quick Tunnel (tanpa domain)

```bash
bash scripts/start.sh
```

Yang terjadi:

1. `uvicorn app.main:public_app --host $APP_HOST --port $APP_PORT` jalan di background (publik), log `data/logs/server.log`, PID `.pids/server.pid`.
2. `uvicorn app.main:app --host $ADMIN_HOST --port $ADMIN_PORT` jalan di background (admin), log `data/logs/admin.log`, PID `.pids/admin.pid`.
3. Jika `cloudflared` terpasang: `cloudflared tunnel --url http://localhost:$APP_PORT` jalan, log `data/logs/tunnel.log`, PID `.pids/tunnel.pid`.
4. URL publik `https://<random>.trycloudflare.com` di-grep dari log tunnel (maks 30 detik) dan ditampilkan. URL ini random dan berganti setiap start.
5. Ctrl+C (atau `bash scripts/stop.sh`) mematikan semua child proses; data tidak dihapus.

Catatan quick tunnel:

- Tanpa akun Cloudflare, tanpa domain. Cukup untuk uji cepat dari HP.
- URL berubah setiap restart → update `PUBLIC_BASE_URL` (atau `BASE_URL`) di `.env` manual setiap kali.
- Tidak ada SLA; Cloudflare bisa membatasi/mematikan quick tunnel.
- Dashboard ada di instance admin: `http://127.0.0.1:1337/dashboard`, tidak lewat tunnel.

### Jalur 2 — Cloudflare Tunnel permanen dengan domain sendiri (tanpa VPS)

Cocok kalau server tetap komputer lokal tapi mau domain tetap, HTTPS, dan tidak buka port.

1. Beli domain (Cloudflare Registrar, Namecheap, dsb.), daftarkan ke akun Cloudflare (ubah nameserver domain ke NS Cloudflare).
2. Install `cloudflared`, lalu:
   ```bash
   cloudflared tunnel login          # buka browser, pilih zone domain
   cloudflared tunnel create venphish
   cloudflared tunnel route dns venphish cam.phish.example.com
   ```
3. Buat config Cloudflare:
   - **Linux/macOS**: `~/.cloudflared/config.yml`
   - **Windows**: `%USERPROFILE%\.cloudflared\config.yml`
   
   ```yaml
   tunnel: venphish
   credentials-file: <path-dari-tunnel-create>\<TUNNEL-UUID>.json
   ingress:
     - hostname: cam.phish.example.com
       service: http://localhost:8080
     - service: http_status:404
   ```
   Path `credentials-file` dicetak oleh `tunnel create`; di Windows biasanya `C:\Users\<user>\.cloudflared\<UUID>.json`.

4. Jalankan dua server + tunnel permanen di tiga terminal:

   **Linux / macOS:**
   ```bash
   # terminal 1: publik (jangan pakai start.sh, nanti quick tunnel ikut jalan)
   source venv/bin/activate && uvicorn app.main:public_app --host 0.0.0.0 --port 8080
   # terminal 2: admin (dashboard)
   source venv/bin/activate && uvicorn app.main:app --host 127.0.0.1 --port 1337
   # terminal 3: tunnel permanen
   cloudflared tunnel run venphish
   ```

   **Windows (cmd):**
   ```bat
   rem terminal 1: publik
   venv\Scripts\activate.bat
   uvicorn app.main:public_app --host 0.0.0.0 --port 8080
   rem terminal 2: admin
   venv\Scripts\activate.bat
   uvicorn app.main:app --host 127.0.0.1 --port 1337
   rem terminal 3: tunnel
   cloudflared tunnel run venphish
   ```

   **Windows (PowerShell):**
   ```powershell
   # terminal 1: publik
   .\venv\Scripts\Activate.ps1
   uvicorn app.main:public_app --host 0.0.0.0 --port 8080
   # terminal 2: admin
   .\venv\Scripts\Activate.ps1
   uvicorn app.main:app --host 127.0.0.1 --port 1337
   # terminal 3: tunnel
   cloudflared tunnel run venphish
   ```

   (atau `cloudflared service install` agar tunnel jadi service Windows dan jalan otomatis saat boot)
5. Set `PUBLIC_BASE_URL=https://cam.phish.example.com` di `.env`, restart server.

Keuntungan: domain stabil, HTTPS otomatis, tanpa port terbuka, IP publik tidak terekspos. Kekurangan: bergantung koneksi rumah/kantor yang harus hidup terus.

### Jalur 3 — VPS + domain + Nginx + Let's Encrypt (produksi)

Ini yang dimaksud bagian lama "VPS + Nginx + systemd", dilengkapi.

**Persiapan VPS** (Ubuntu 22.04/24.04, contoh IP `203.0.113.10`):

```bash
apt update && apt install -y python3 python3-venv nodejs npm nginx certbot python3-certbot-nginx git
```

**DNS**: buat record `A` `cam.phish.example.com` → `203.0.113.10` (tunggu propagasi).

**Proyek + venv**:

```bash
mkdir -p /opt && cd /opt
git clone https://github.com/venator666/ven_phish.git ven_phish && cd ven_phish
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
(cd wa_service && npm install)
cp .env.example .env   # edit: PUBLIC_BASE_URL, dashboard, Telegram, DATA_DIR
```

**Systemd** dua service: publik (diproksi Nginx) dan admin (loopback, dashboard).

`/etc/systemd/system/venphish-public.service`:

```ini
[Unit]
Description=VenPhish public
After=network.target

[Service]
WorkingDirectory=/opt/ven_phish
ExecStart=/opt/ven_phish/venv/bin/uvicorn app.main:public_app --host 127.0.0.1 --port 8080
Restart=always
RestartSec=3
User=www-data
Group=www-data

[Install]
WantedBy=multi-user.target
```

`/etc/systemd/system/venphish-admin.service`:

```ini
[Unit]
Description=VenPhish admin (dashboard)
After=network.target

[Service]
WorkingDirectory=/opt/ven_phish
ExecStart=/opt/ven_phish/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 1337
Restart=always
RestartSec=3
User=www-data
Group=www-data

[Install]
WantedBy=multi-user.target
```

`chown -R www-data:www-data /opt/ven_phish` agar `data/` bisa ditulis, lalu:

```bash
systemctl daemon-reload
systemctl enable --now venphish-public venphish-admin
systemctl status venphish-public venphish-admin
```

Keduanya bind `127.0.0.1`: hanya Nginx yang bisa mencapai 8080, dan dashboard 1337 hanya lewat SSH tunnel.

**Nginx** `/etc/nginx/sites-available/venphish`:

```nginx
server {
    listen 80;
    server_name cam.phish.example.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    client_max_body_size 10m;   # camshot maks 5 MB
}
```

Catatan: hanya instance publik (8080) yang diproksi. `/ws`, `/data`, dan `/dashboard` ada di 1337 dan sengaja tidak diekspos Nginx.

```bash
ln -s /etc/nginx/sites-available/venphish /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
certbot --nginx -d cam.phish.example.com    # HTTPS + auto-renew
```

Reload setelah `.env` berubah: `systemctl restart venphish-public venphish-admin`.

Akses dashboard di VPS lewat SSH tunnel lokal: `ssh -L 1337:127.0.0.1:1337 user@vps`, lalu buka `http://127.0.0.1:1337/dashboard`.

**Firewall**: `ufw allow 22,80,443/tcp`.

**Backup**: `data/app.db` dan `data/camshots/` cukup di-rsync; tanpa backup, semua hasil capture hilang kalau VPS rusak.

### Perbandingan

| | Quick Tunnel | Named Tunnel | VPS + Nginx |
|---|---|---|---|
| Butuh domain | tidak | ya | ya |
| Butuh VPS | tidak | tidak | ya |
| URL stabil | tidak | ya | ya |
| Port terbuka | tidak | tidak | 80/443 |
| Cocok untuk | uji cepat | server lokal permanen | produksi, uptime tinggi |

### Checklist produksi

- [ ] `DASHBOARD_PASS` diganti dari default
- [ ] `PUBLIC_BASE_URL` = URL publik final (pakai `https://`)
- [ ] `ADMIN_BASE_URL` = `http://127.0.0.1:1337` (atau URL SSH tunnel)
- [ ] Telegram token/chat_id sudah diuji
- [ ] `wa_service` bisa `npm install` dan `node index.js --phone=+62...` jalan
- [ ] HTTPS aktif (cek ikon gembok; kamera butuh ini)
- [ ] Port 8080 tidak terekspos publik
- [ ] Port 1337 hanya loopback (dashboard tidak pernah lewat tunnel)
- [ ] Backup `data/` terjadwal



## Struktur Proyek

```
ven_phish/
├── app/              # FastAPI backend (routers, services, templates)
├── static/           # clone situs + modul JS (capture, order, boot)
├── data/             # app.db, camshots, logs
├── scripts/          # mirror_site.py, start.sh, stop.sh, e2e_check.py
├── tests/            # unittest per phase
├── wa_service/       # Baileys OTP trigger
├── PRD.md DESIGN.md PROGRESS.md CONTEXT.md PROMPTS.md README.md
```

## Database

Skema di DESIGN.md §4. File: `data/app.db` (SQLite). Tabel: `sessions`, `orders`, `otp_events`, `camshots`, `locations`, `events`, `spear_campaigns`.

## Logging

Log ke console dan `data/logs/app.log` (JSON per baris, rotasi harian tengah malam, retensi 14 hari). Contoh baris:

```json
{"ts": "2026-12-08T14:41:00+00:00", "level": "INFO", "msg": "event", "kind": "otp.captured", "session_id": "..."}
```

## Troubleshooting

| Masalah | Solusi |
|---|---|
| Kamera tidak muncul | Pastikan HTTPS (tunnel) — `getUserMedia` butuh secure context |
| OTP tidak terkirim | Cek log `wa_service`; nomor harus E.164; tunggu 10 menit jika rate-limited |
| Cloudflared tidak ada | Install via package manager, atau jalankan tanpa tunnel (localhost) |
| Dashboard 401 | Cek `DASHBOARD_USER` / `DASHBOARD_PASS` di `.env` |
| Clone tampil tanpa CSS/JS (halaman putih/polos) | Aset clone memakai path absolut `/static/version.../...`. Mount `/static` sudah fallback ke `static/clone/static/`. Jika masih 404: jalankan `python scripts/check_assets.py` lalu `python scripts/mirror_site.py <url> --post-only --skip-cta` atau `--assets-only` |
| Clone bagus di `localhost` tapi jelek lewat tunnel | Hampir selalu cache/CDN atau aset yang memang tidak terunduh. Cek DevTools → Network (filter 404), hard reload (Ctrl+Shift+R). URL Quick Tunnel berganti tiap restart → update `PUBLIC_BASE_URL` |
| `python3` tidak dikenali (Windows) | Gunakan `python` atau `py -3.11`; di PowerShell/cmd jangan pakai `python3` |
| `source venv/bin/activate` gagal di Windows | Gunakan `venv\Scripts\activate.bat` (cmd) atau `.\venv\Scripts\Activate.ps1` (PowerShell) |
| Error `0x80070002` saat `python3` | Instalasi Python rusak/hilang; pakai `py -3.11` atau install ulang Python dari python.org |
| Aktivasi venv diblokir PowerShell (`running scripts is disabled`) | `Set-ExecutionPolicy -Scope Process RemoteSigned` lalu ulangi `Activate.ps1` |
| Telegram tidak kirim | Cek token & chat_id; bot harus sudah di-start oleh user |
| `scripts/*.sh` syntax error | Line ending harus LF (`bash -n scripts/start.sh` untuk cek) |
| URL tunnel mati / Telegram menunjuk URL lama | Quick tunnel berganti URL tiap restart; update `PUBLIC_BASE_URL` (atau `BASE_URL`) lalu restart server |
| Dashboard tidak bisa dibuka di 8080 | Memang: 8080 = instance publik tanpa dashboard. Buka `http://127.0.0.1:1337/dashboard` (instance admin) |
| Root 1337 menampilkan halaman toko | Instance lama masih jalan. Restart admin: `uvicorn app.main:app --host 127.0.0.1 --port 1337`; `/` sekarang redirect ke `/dashboard` |
| `/dashboard` 404 padahal server jalan | Kamu mengakses instance publik (`public_app`). Jalankan juga `uvicorn app.main:app --port 1337` |
| Dashboard jalan di 8080 padahal harusnya 1337 | Kamu menjalankan `app.main:app` di 8080. Pakai `app.main:public_app` untuk 8080 dan `app.main:app` untuk 1337 |
| Kamera jalan tapi dashboard kosong | Cek `data/logs/server.log`; pastikan cookie `cpsid` tidak terblokir (mode incognito bisa memblokir cookie pihak ketiga) |
| WebSocket dashboard tidak connect | Dashboard ada di 1337; pastikan membuka `ws://127.0.0.1:1337/ws`. Di Nginx tidak perlu `location /ws` karena WS tidak diekspos publik. Token dari `GET /dashboard/ws-token` |
| Upload camshot 413 | File > 5 MB; naikkan juga `client_max_body_size` Nginx |
| Dimensi camshot NULL | Install Pillow di venv server |

## Dokumentasi

- `PRD.md` — requirement produk
- `DESIGN.md` — arsitektur teknis
- `PROGRESS.md` — status implementasi
- `CONTEXT.md` — konteks untuk AI assistant
- `PROMPTS.md` — prompt siap pakai untuk Cline
