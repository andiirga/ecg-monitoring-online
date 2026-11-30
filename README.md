# ECG Monitoring Online — paket awal

## Isi
- Flask dashboard admin
- Database PostgreSQL melalui `DATABASE_URL`
- Endpoint ESP32 menerima batch sampel
- Laporan PDF sederhana
- CSS responsif untuk HP/laptop
- Contoh fungsi pengiriman batch ESP32

## Penting
Ini prototipe edukasi. Gunakan data simulasi/demo dan alias, bukan identitas atau rekam medis pasien sungguhan. Sistem ini bukan alat diagnosis. Jangan menghubungkan elektroda ke tubuh saat ESP32 terhubung langsung ke laptop/USB/mains tanpa isolasi listrik medis yang sesuai.

## Deployment ringkas
1. Buat database PostgreSQL di Neon dan salin connection string.
2. Upload folder proyek ke repository GitHub.
3. Buat Web Service di Render dari repository tersebut.
4. Build command: `pip install -r requirements.txt`
5. Start command: `gunicorn app:app`
6. Isi environment variables:
   - `DATABASE_URL`: connection string PostgreSQL dari Neon
   - `SECRET_KEY`: string acak panjang
   - `ADMIN_USER`: nama login admin
   - `ADMIN_PASSWORD_HASH`: hash password admin
   - `DEVICE_API_KEY`: token acak panjang untuk ESP32

## Membuat password hash admin
Jalankan lokal:
```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('GANTI_DENGAN_PASSWORD_KUAT'))"
```
Masukkan hasilnya ke `ADMIN_PASSWORD_HASH` di Render. Jangan menaruh password asli di kode atau repository.

## Alur penggunaan
1. Buka URL Render, login sebagai admin.
2. Tambah pasien demo menggunakan kode dan alias.
3. Klik Mulai sesi. Catat ID sesi yang tampil sebagai notifikasi.
4. Isi URL endpoint, token, dan ID sesi pada sketch ESP32.
5. Firmware ESP32 mengirim sampel dalam batch ke `/api/ecg/batch`.
6. Riwayat dan PDF tersedia di dashboard.

## Catatan integrasi
`ECG_BATCH_SENDER_EXAMPLE.ino` adalah contoh fungsi, bukan firmware lengkap pengganti sketch OLED/buzzer yang sudah ada. Panggil `queueEcgSample()` pada jalur sampling dan `sendBatchToCloud()` dari jalur komunikasi secara berkala. Library tambahan ESP32: ArduinoJson.
