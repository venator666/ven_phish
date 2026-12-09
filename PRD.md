# PRD — CamPhish Plus

## 1. Ringkasan Produk

CamPhish Plus adalah tool red teaming yang menggabungkan:
- Clone statis situs e-commerce target (contoh: royalselangor.com) sebagai pretext.
- Alur order palsu yang mengumpulkan data korban.
- Capture OTP WhatsApp secara capture-only (passive).
- Capture camshot dan GPS dari browser korban.
- Dashboard real-time dan notifikasi Telegram.

Tool dijalankan lokal, diekspos via Cloudflare Tunnel atau domain produksi, dan berjalan sampai dihentikan operator (Ctrl+C).

## 2. Tujuan

- Menyediakan bukti red team bahwa alur verifikasi order dapat dieksploitasi untuk mengambil OTP dan data pribadi.
- Memberikan visibilitas real-time kepada operator atas sesi yang masuk.
- Menjaga seluruh data capture tetap di bawah kendali operator (self-hosted).

## 3. Non-Tujuan

- Tidak melakukan pengambilalihan akun WhatsApp (OTP tidak direlay ke WhatsApp).
- Tidak mengirim OTP ulang secara otomatis tanpa aksi target.
- Tidak melakukan eksploitasi browser di luar izin standar (getUserMedia, geolocation).

## 4. Aktor

- **Operator (red teamer)**: menjalankan server, memantau dashboard, menghentikan campaign.
- **Target**: pengunjung link, menjalankan alur order, memasukkan OTP.

## 5. Asumsi & Keputusan Terkunci

| Keputusan | Nilai |
|---|---|
| Mode OTP | Capture-only (passive) |
| Sumber katalog | Mirroring statis |
| Timing izin kamera | Di awal akses link, saat menunggu OTP |
| Trigger OTP | WhatsApp Web automation (library/protocol level) |
| Deployment | Cloudflare Tunnel (dev) / VPS + domain kustom (prod) |
| Penyimpanan camshot | Penuh (semua snapshot disimpan) |
| Alerting | Web dashboard + Telegram bot |
| Masa hidup | Sampai operator menghentikan (Ctrl+C / shutdown) |

## 6. Alur Pengguna (Target)

1. Target membuka link (domain tunnel/produksi).
2. Halaman clone katalog tampil; kamera dan lokasi diminta saat target berada di halaman menunggu OTP (bukan langsung saat landing).
3. Target menelusuri katalog, memilih produk, menekan "Pesan".
4. Target mengisi form order: nama, nomor WhatsApp, alamat, email.
5. Target diarahkan ke halaman "Verifikasi WhatsApp" dengan countdown.
6. Backend memicu pengiriman OTP ke nomor target via WhatsApp automation.
7. Target memasukkan OTP 6 digit di halaman clone.
8. Halaman clone mengirim OTP ke backend (capture-only).
9. Target melihat halaman "Pesanan diterima" sebagai penutup.
10. Operator melihat sesi lengkap di dashboard dan Telegram.

## 7. Alur Operator

1. Operator menyiapkan `.env` (domain, token Telegram, nomor WA automation).
2. Operator menjalankan `scripts/start.sh` — server, tunnel, dan WhatsApp automation aktif.
3. Dashboard terbuka di `http://localhost:8080/dashboard`.
4. Setiap event baru (sesi, form, OTP, camshot, GPS) muncul real-time.
5. Operator menghentikan dengan Ctrl+C; data tetap tersimpan.

## 8. Requirement Fungsional

### FR-01 Clone Katalog
- Mirror HTML, CSS, JS, dan aset gambar dari situs target.
- Rewrite semua URL absolut menjadi relatif.
- Ganti tombol "Beli/Pesan" menjadi route internal `/order/start`.
- Halaman produk, kategori, dan beranda harus dapat diakses offline.

### FR-02 Session Management
- Setiap kunjungan mendapat `session_id` unik (UUID v4).
- Session disimpan di database dengan timestamp, IP, user-agent, fingerprint.
- Session bertahan sampai operator menghapus atau campaign berakhir.

### FR-03 Camera Capture
- Meminta izin `getUserMedia` hanya saat target berada di halaman menunggu OTP.
- Mengambil snapshot periodik (interval konfigurabel, default 3 detik).
- Mengirim snapshot ke backend via `fetch` multipart.
- Menyimpan semua snapshot penuh (tidak ada sampling/downscale paksa selain kompresi JPEG wajar).

### FR-04 GPS Capture
- Meminta izin `navigator.geolocation` bersamaan dengan kamera.
- Mengirim koordinat, akurasi, dan timestamp.
- Fallback ke IP-based geolocation jika izin ditolak.

### FR-05 Order Form
- Field: nama lengkap, nomor WhatsApp (format E.164), alamat, email, produk yang dipilih.
- Validasi client-side dan server-side.
- Submit ke `/api/order` dengan `session_id`.

### FR-06 OTP Trigger
- Endpoint `/api/otp/trigger` menerima nomor WhatsApp target.
- Memanggil service WhatsApp automation untuk meminta OTP dikirim.
- Mengembalikan status `sent` / `failed` / `rate_limited`.

### FR-07 OTP Capture
- Endpoint `/api/otp/capture` menerima 6 digit OTP + `session_id`.
- Menyimpan OTP dengan timestamp.
- Memicu notifikasi Telegram segera.

### FR-08 Dashboard
- Halaman `/dashboard` menampilkan daftar sesi: ID, waktu, nomor WA, status OTP, jumlah camshot.
- Halaman `/dashboard/session/{id}` menampilkan detail: form, OTP, galeri camshot, peta lokasi, timeline event.
- Update real-time via WebSocket.

### FR-09 Telegram Alert
- Bot mengirim pesan untuk event: sesi baru, form submit, OTP diterima, camshot pertama.
- Format pesan berisi ringkasan + link ke dashboard.

### FR-10 Kill Switch
- Ctrl+C pada proses utama menghentikan server, tunnel, dan automation.
- Tidak ada data yang dihapus otomatis.

## 9. Requirement Non-Fungsional

- **Kecepatan**: dashboard menerima event < 2 detik setelah capture.
- **Ketahanan**: kegagalan WhatsApp automation tidak memblokir alur form/kamera.
- **Keamanan data**: camshot dan OTP disimpan di disk lokal, akses dashboard dibatasi basic auth.
- **Portabilitas**: berjalan di Linux/macOS dengan Python 3.11+ dan Chrome/Chromium.
- **Observability**: semua event tercatat di `data/logs/`.

## 10. Kriteria Keberhasilan

- Satu sesi end-to-end (link → form → OTP → camshot → dashboard) berhasil tanpa error.
- OTP muncul di dashboard < 2 detik setelah target submit.
- Camshot tersimpan dan dapat dilihat di galeri.
- Telegram menerima minimal 3 notifikasi per sesi (form, OTP, camshot pertama).

## 11. Di Luar Scope V1

- Multi-target campaign management.
- AI face recognition / clustering.
- Reverse proxy dinamis (hanya mirroring statis).
- Relay OTP ke WhatsApp (hanya capture-only).