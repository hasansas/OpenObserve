# Panduan Penggunaan OpenObserve untuk Monitoring Error

**Ditinjau:** 18 Desember 2026. **Acuan konfigurasi contoh:** OpenObserve `v1.1.1`, Vector `0.59.0-alpine`, organization `default`, stream log `winston_logs`. Nama aplikasi contoh adalah `RESTful-API`, dengan label `LOG_SERVICE=restful-api`; sesuaikan dengan aplikasi Anda.

Panduan ini menjelaskan cara melihat error, mencari penyebab, membuat dashboard/alert, dan memeriksa aliran log. Instalasi tersedia pada [README](README.md#setup-baru); query siap adaptasi tersedia pada [CONTOH-QUERY.md](CONTOH-QUERY.md). Dokumentasi resmi dapat mengikuti rilis lebih baru: letak/tulisan tombol dapat berbeda pada versi terpasang. Cari fungsi yang setara; fitur Enterprise/Cloud bukan prasyarat langkah dasar di sini.

## Daftar isi

1. [Cakupan dan alur log](#1-apa-yang-dipantau-oleh-setup-ini)
2. [Cek error terbaru](#2-cek-error-terbaru-langkah-demi-langkah)
3. [Waktu, timezone, dan refresh](#3-rentang-waktu-timezone-dan-refresh)
4. [Membaca detail dan nama field](#4-membaca-detail-error-dan-mengenali-field)
5. [Mencari dan menelusuri error](#5-mencari-error-dan-menelusuri-konteks)
6. [Contoh investigasi insiden](#6-contoh-investigasi-insiden)
7. [Dashboard](#7-membuat-dashboard-error)
8. [Alert/notifikasi](#8-membuat-alert-error)
9. [Retensi dan kapasitas](#9-retensi-kapasitas-dan-batas-ingestion)
10. [Pemeriksaan Docker/Vector](#10-memeriksa-container-dan-aliran-log)
11. [Backup, update, pemulihan](#11-backup-update-dan-pemulihan)
12. [Troubleshooting](#12-troubleshooting-pencarian-dan-pipeline)
13. [Rutinitas dan rujukan](#13-rutinitas-operasional-dan-rujukan)

## 1. Apa yang dipantau oleh setup ini

```mermaid
flowchart LR
    A[Aplikasi menulis log JSON] --> B[File log di LOG_DIR]
    B --> C[Vector membaca file .log]
    C --> D[Parse JSON dan timestamp WIB]
    D --> E[OpenObserve: default / winston_logs]
    E --> F[Logs: pencarian dan detail]
    E --> G[Dashboard dan alert yang dikonfigurasi]
```

| Komponen | Konfigurasi saat ini |
| --- | --- |
| Sumber file | Satu folder backend pada `LOG_DIR` di `.env` |
| Mount di Vector | `/var/log/winston`, read-only |
| Pola file | `*.log` dan `*.log.[0-9]*`, tidak rekursif; `.gz` dikecualikan |
| Pengiriman | HTTP internal `http://openobserve:5080/api/default/winston_logs/_json` |
| Penguraian | Satu objek JSON per baris; nested error/request dipertahankan untuk ingestion |
| Timestamp | Format Winston (termasuk pecahan detik) atau RFC3339; tanpa offset memakai `LOG_TIMEZONE` |
| Data OpenObserve | `OPENOBSERVE_DATA_DIR`; default instalasi baru `./oo-data` |
| Checkpoint dan buffer disk Vector | `VECTOR_DATA_DIR`; default instalasi baru `./vector-data` |

Rincian yang perlu dipahami sebelum menyimpulkan hasil pencarian:

- **Level yang tersedia mengikuti logger aplikasi.** Jika transport file hanya menulis `error`, maka `info`, `warn`, `debug`, dan request sukses tidak tersedia. Vector membaca semua baris JSON pada file yang cocok tanpa filter level. Metrik CPU dan traces membutuhkan pengumpulan tersendiri.
- Respons HTTP 4xx bisa dicatat aplikasi pada level `error`. `level = 'error'` tidak selalu berarti HTTP 500. Gunakan field status jika ingin khusus server error.
- Yang dikumpulkan mengikuti `LOG_DIR`, bukan semua project yang ada pada komputer. Mengubah folder sumber tidak memberi label aplikasi otomatis pada data lama.
- File `.log.1` dan rotasi angka lain kini dibaca. `.gz` dan subfolder tetap dikecualikan; arsip terkompresi membutuhkan backfill yang menghindari duplikasi. Rotasi/penghapusan sebelum terbaca tetap dapat membuat celah data.
- Tidak adanya error baru bukan bukti API sehat atau pipeline aktif. Pastikan aliran log dan kesehatan layanan diperiksa terpisah.
- Hitungan event adalah jumlah catatan log, bukan selalu jumlah request unik. Satu request dapat mencatat beberapa error; replay file juga dapat membuat duplikasi.

Gunakan `docker compose` langsung dari folder deployment. Pilih Docker context yang sesuai dengan engine tempat layanan berjalan; lihat [Docker context pada README](README.md#docker-context-dan-deployment-yang-sudah-ada). Konfigurasi tersedia di [Compose](docker-compose.yml) dan [Vector](vector.toml). Penambahan sumber, label service/environment, atau logging request memerlukan perubahan konfigurasi/aplikasi tersendiri.

## 2. Cek error terbaru langkah demi langkah

1. Pastikan container berjalan sesuai [README](README.md#setup-baru).
2. Buka [http://localhost:5080/](http://localhost:5080/) jika port default. Jika `.env` memakai port lain, gunakan port tersebut. `localhost` adalah komputer tempat browser berjalan; untuk server remote gunakan alamat deployment atau SSH tunnel yang disediakan.
3. Login memakai akun yang dikonfigurasi saat setup. Nilai `ZO_ROOT_USER_*` digunakan oleh Compose untuk bootstrap root dan autentikasi Vector; mengubah `.env` saja jangan dianggap sebagai prosedur reset akun yang sudah tersimpan.
4. Pilih organization **`default`** pada pemilih organisasi.
5. Buka **Logs** dari navigasi.
6. Pilih stream **`winston_logs`**, tipe **logs** bila diminta. Stream biasanya tersedia setelah ingestion pertama berhasil.
7. Pilih waktu **Last 1 hour** atau rentang relatif setara.
8. Pada mode **non-SQL**, isi filter:

   ```sql
   level = 'error'
   ```

9. Klik **Run query**. Jika hasil kosong, hapus filter dan coba **Last 24 hours**, lalu rentang yang mencakup tanggal error.
10. Tampilkan kolom `_timestamp`, `level`, dan `message`. Klik sebuah baris untuk membuka **Source Details / detail JSON**. Gunakan field error/request di dalamnya untuk investigasi.

Jika lebih nyaman menggunakan SQL, aktifkan **SQL Mode** pada toolbar atau menu **More / tiga titik**. Pada UI yang lebih baru, opsi berada pada **More → Set Once → SQL Mode**. Jalankan:

```sql
SELECT *
FROM "winston_logs"
WHERE level = 'error'
ORDER BY _timestamp DESC
LIMIT 100
```

**Gunakan filter pendek ketika SQL Mode mati; gunakan query `SELECT ...` ketika SQL Mode aktif.** Jangan menempel query lengkap pada tempat yang mengharapkan filter saja. [Panduan Logs resmi](https://openobserve.ai/docs/user-guide/data-exploration/logs/logs/), [contoh mode query](https://openobserve.ai/docs/user-guide/data-exploration/example-queries/).

## 3. Rentang waktu, timezone, dan refresh

### 3.1 Pilih rentang yang sesuai

| Kebutuhan | Contoh rentang |
| --- | --- |
| Memantau kejadian baru | Last 15 minutes atau Last 1 hour |
| Error hari ini | Last 24 hours, kemudian persempit |
| Insiden pada jam tertentu | Absolute dengan awal/akhir yang jelas |
| Memeriksa backfill | Rentang mencakup tanggal asli log; tidak cukup Last 15 minutes |

Rentang waktu UI tetap membatasi query SQL. `LIMIT 100` membatasi baris hasil, bukan membatalkan batas waktu atau menjamin scan sedikit. Mulai dari jendela kecil sebelum memperluas pencarian.

### 3.2 Bedakan waktu kejadian dan waktu log diterima

Setup mencoba memakai waktu kejadian asli sebagai `_timestamp`. Log tanggal 16 Desember yang baru terkirim pada 18 Desember tetap dicari pada tanggal 16 jika parsing berhasil.

Contoh: `2026-12-18 10:15:00` dengan asumsi WIB berarti `2026-12-18 03:15:00 UTC`. Cocokkan timezone tampilan pada browser/UI dengan timezone waktu insiden. Jika timestamp backend sebenarnya UTC tetapi diparse WIB, hasil bisa bergeser tujuh jam.

Parser mendukung format Winston dengan/tanpa pecahan detik dan RFC3339 ber-offset. Jika parsing gagal, `_timestamp` memakai waktu penerimaan dan `timestamp_parse_error=true`; `timestamp_source` membedakan `application` dari `received`. JSON yang tidak valid disimpan sebagai `raw_log` dengan `parse_error=true`. Cari kedua flag itu untuk memeriksa kualitas pipeline; jangan memalsukan tanggal kejadian agar log tampak baru.

### 3.3 Refresh dan histogram

- Untuk memantau, gunakan auto-refresh, misalnya 30–60 detik jika tersedia, dengan jendela relatif.
- Untuk investigasi tetap, matikan auto-refresh dan gunakan Absolute agar hasil tidak terus bergeser.
- Histogram menunjukkan distribusi event. Klik/seleksi lonjakan jika UI mendukungnya, lalu periksa jendela waktu yang dipakai setelah zoom.
- Jika data baru tertunda, jalankan query kembali; gunakan refresh cache bila versi UI menyediakan opsi itu.

[Pengaturan waktu dan tampilan Logs](https://openobserve.ai/docs/user-guide/data-exploration/logs/logs/).

## 4. Membaca detail error dan mengenali field

### 4.1 Contoh log sumber

Contoh berikut **ilustrasi**, bukan data pengguna atau bukti kejadian nyata. Struktur memakai log JSON per baris dengan field yang dikenali parser bawaan:

```json
{
  "timestamp": "2026-12-18 10:15:00",
  "level": "error",
  "message": "API Error",
  "statusCode": 500,
  "error": {
    "name": "SequelizeDatabaseError",
    "message": "permission denied for table bookings",
    "stack": "SequelizeDatabaseError: permission denied ..."
  },
  "request": {
    "method": "POST",
    "url": "/api/bookings",
    "userId": "example-user-001"
  }
}
```

Tidak semua catatan punya seluruh field ini. Sesuaikan logger aplikasi atau pemetaan Vector jika nama field sumber berbeda. `message` dapat hanya berisi `API Error`, sementara penyebab rinci berada di `error.message`. Mencari `permission denied` hanya pada `message` bisa menghasilkan nol meskipun detail error ada.

### 4.2 Periksa nama field setelah ingestion

1. Jalankan `SELECT * FROM "winston_logs" ORDER BY _timestamp DESC LIMIT 10` dalam SQL Mode.
2. Buka satu record dan cari field status, error, request, serta stack.
3. Buka **Streams → winston_logs → Schema / Schema Settings** untuk melihat nama kolom dan tipe sebenarnya. Pada UI baru, pengaturan berada pada panel Stream Detail.
4. Salin nama field dari UI saat membuat query. Nested JSON dapat diratakan atau dipertahankan menurut konfigurasi/versi; jangan menganggap `error.message`, `error_message`, atau `statusCode` pasti menjadi nama kolom SQL yang sama.

| Makna | Field sumber | Contoh kolom untuk query; wajib cocokkan dengan schema |
| --- | --- | --- |
| Waktu pencarian | Dibentuk Vector | `_timestamp` |
| Level | `level` | `level` |
| Pesan umum | `message` | `message` |
| Status HTTP | `statusCode` | `status_code` (integer) pada record baru |
| Pesan penyebab | `error.message` | `error_message` pada record baru |
| Nama error | `error.name` | `error_name` pada record baru |
| Stack trace | `error.stack` | `error_stack` pada record baru |
| URL | `request.url` | `request_url` pada record baru |
| Method | `request.method` | `request_method` pada record baru |
| Identitas request | Jika aplikasi menulisnya | Nama sesuai logger; belum dijamin tersedia |
| Asal file | Metadata file source Vector | `log_file` pada record baru |

Kolom SQL dengan titik/camel case gunakan nama persis dan kutip ganda, misalnya `"error.message"` atau `"statusCode"`. Nilai teks memakai kutip tunggal, misalnya `'error'`. Jika field masih berupa objek, gunakan field scalar yang tersedia atau fungsi JSON yang sesuai; mengganti tanda kutip tidak otomatis membuat nested path menjadi kolom.

Setup menambahkan field canonical scalar serta `service` dan `environment` setelah parsing. Field tanpa nilai sumber tetap dapat tidak muncul di schema sampai data yang relevan masuk. Riwayat dari konfigurasi lama tidak diubah dan mungkin belum memiliki label aplikasi. Mengubah flatten/schema sekarang tidak otomatis memperbaiki data historis. [Stream Details dan schema](https://openobserve.ai/docs/user-guide/data-processing/streams/stream-details/).

### 4.3 Urutan membaca satu error

1. `_timestamp`: cocokkan dengan laporan pengguna.
2. Status, method, URL: operasi apa yang gagal?
3. Pesan penyebab dan nama error: autentikasi, izin database, timeout, atau validasi?
4. Stack trace: cari frame pertama yang berasal dari kode aplikasi; bedakan dari lokasi library seperti `node_modules`.
5. Identitas request/user jika tersedia: apakah terkait satu request atau banyak kejadian?
6. Error sekitar waktu itu: satu kegagalan awal dapat menimbulkan error lanjutan.

`requestId`/`traceId` adalah korelasi yang lebih kuat daripada URL atau user ID. Jika aplikasi belum mencatatnya, urutan waktu dan URL hanya membantu mempersempit dugaan, bukan membuktikan semua baris berasal dari request yang sama.

## 5. Mencari error dan menelusuri konteks

### 5.1 Pilih jenis pencarian

| Tujuan | Pendekatan |
| --- | --- |
| Semua error tercatat | `level = 'error'` |
| Potongan pesan pada satu field | `str_match_ignore_case(message, 'timeout')` atau pada field pesan penyebab |
| Kata pada field full-text | `match_all('timeout')`; tidak mencari semua kolom secara otomatis |
| Khusus HTTP 5xx | Filter field status numerik, setelah memeriksa schema |
| Endpoint/user/request tertentu | Filter field yang benar-benar dicatat aplikasi |
| Tren/frekuensi | `COUNT(*)`, pengelompokan, dan `histogram` |

Lihat [contoh query](CONTOH-QUERY.md). Gunakan query baseline tanpa filter dulu jika ragu, baru tambah satu kondisi setiap kali.

### 5.2 Contoh mencari error PostgreSQL

1. Pilih stream dan rentang waktu insiden.
2. Coba full-text `match_all('permission')`.
3. Jika hasil kosong, periksa field pesan rinci dan cari langsung pada field tersebut. Contoh, **hanya jika kolomnya bernama `error_message`**:

   ```sql
   SELECT *
   FROM "winston_logs"
   WHERE str_match_ignore_case("error_message", 'permission denied')
   ORDER BY _timestamp DESC
   LIMIT 100
   ```

4. Buka record, catat tabel yang ditolak, role/konteks jika dicatat, dan endpoint terkait.
5. Bedakan `password authentication failed`, `permission denied`, dan `connection refused`; masing-masing membutuhkan pemeriksaan berbeda.

### 5.3 Search Around

Pada record detail, gunakan **Search Around** bila tersedia untuk mengambil record sebelum/sesudahnya. Mulai dari sekitar 10–20 record.

Hasil Search Around dapat mengabaikan filter pencarian awal. Periksa waktu, file/service, dan identitas korelasi setiap record. Kedekatan record bukan jaminan satu request. Jika logger hanya mencatat error, request sukses tidak tersedia untuk ditelusuri. Alternatifnya, gunakan jendela Absolute ±5 menit dan filter korelasi yang tersedia. [Search Around](https://openobserve.ai/docs/user-guide/data-exploration/logs/search-around/).

### 5.4 Simpan, bagikan, dan ekspor pencarian

- Gunakan **Saved Views / Save View** jika tersedia, misalnya `api_errors_recent`, `postgres_permission_errors`, dan `http_5xx`.
- Pastikan organisasi, stream, mode query, filter, dan rentang waktu saat membuka kembali view.
- Gunakan **Share Link** untuk investigasi dengan waktu Absolute. Penerima tetap memerlukan akses ke instance dan data.
- Jika tersedia, ekspor hasil sebagai CSV/JSON untuk analisis lokal. Ekspor dibatasi oleh query, jumlah hasil, dan fitur versi; jangan menganggap satu ekspor berisi seluruh riwayat.
- Sebelum membagikan log, hapus token, password, data pribadi, dan parameter URL sensitif. Jangan membuat dashboard publik untuk memudahkan berbagi log internal.

[Saved Views dan ekspor](https://openobserve.ai/docs/user-guide/data-exploration/logs/logs/).

## 6. Contoh investigasi insiden

### Kasus A — Setelah restore, API gagal membaca tabel

1. Cari error pada waktu setelah restore dengan field pesan yang memuat `permission denied`.
2. Baca nama tabel/schema dan endpoint pada record.
3. Pastikan aplikasi/backup mengarah ke database serta role yang dimaksud. Log OpenObserve saja tidak membuktikan koneksi database yang sebenarnya; konfirmasi melalui PostgreSQL.
4. Periksa grant pada database yang tepat. Restore dengan `--no-acl` dapat meninggalkan role aplikasi/backup tanpa akses.
5. Ikuti [troubleshooting akses tabel PostgreSQL](../../setup-postgresql.md#101-backup-can-connect-but-cannot-read-tables-after-restore).
6. Setelah perbaikan, ulangi satu operasi uji yang terkontrol, lalu periksa jendela waktu baru. Log error lama tetap tersimpan; hasil pencarian historis tidak hilang hanya karena masalah telah diperbaiki.

### Kasus B — Banyak timeout pada satu endpoint

1. Cari `timeout`, `ETIMEDOUT`, atau kode yang benar-benar tampil pada pesan penyebab.
2. Kelompokkan berdasarkan URL dan waktu, menggunakan [query tren](CONTOH-QUERY.md#4-query-agregasi-untuk-tren-dan-dashboard).
3. Periksa apakah lonjakan dimulai setelah deployment/perubahan konfigurasi.
4. Gunakan stack trace untuk melihat dependensi yang gagal, misalnya database atau API eksternal.
5. Periksa layanan terkait. Stack trace menunjukkan lokasi kegagalan teramati, belum tentu akar penyebab terakhir.

### Kasus C — Tidak terlihat error setelah pengguna melapor

1. Cocokkan timezone, rentang Absolute, organization, stream, dan project pada `LOG_DIR`.
2. Hapus filter level/status/keyword dan jalankan baseline.
3. Pastikan kode aplikasi memang menulis kegagalan itu ke file yang dipantau; error browser/frontend tidak otomatis menjadi log backend.
4. Periksa Vector dan ingestion sebelum menyimpulkan aplikasi tidak bermasalah.

## 7. Membuat dashboard error

1. Buka **Dashboards → New dashboard / Add dashboard**.
2. Isi nama `API Error Monitoring`, lalu simpan.
3. Tambahkan panel dan pilih stream `winston_logs`. Gunakan SQL/visual builder sesuai versi.
4. Gunakan contoh panel berikut. Untuk kolom optional, cocokkan nama dengan schema terlebih dahulu.

| Panel | Visual | Data |
| --- | --- | --- |
| Total error tercatat | Stat / Number | `COUNT(*)` dengan `level = 'error'` |
| Error per 5 menit | Line / Bar | Histogram 5 menit dan hitungan |
| Status HTTP | Bar | Hitungan berdasarkan field status |
| Penyebab terbanyak | Table / Bar | Top pesan/nama error rinci |
| Endpoint terdampak | Table | Top URL pada event error |

5. Untuk panel tren, gunakan sumbu waktu hasil `histogram` dan nilai `error_count`. [SQL panel](CONTOH-QUERY.md#4-query-agregasi-untuk-tren-dan-dashboard).
6. Set waktu dashboard, misalnya 24 jam, dan refresh yang masuk akal. Cocokkan hasil dengan Logs pada jendela waktu yang sama.
7. Simpan dan, bila tersedia, ekspor JSON konfigurasi dashboard sebagai cadangan. Ekspor konfigurasi tidak mencadangkan data log.

Judul panel sebaiknya **jumlah error tercatat**, bukan **error rate (%)**. Persentase gagal terhadap total request memerlukan data request sukses dan gagal yang belum disediakan pipeline ini. [Panduan dashboard](https://openobserve.ai/docs/user-guide/analytics/dashboards/dashboards-in-openobserve/), [pengelolaan/ekspor dashboard](https://openobserve.ai/docs/user-guide/analytics/dashboards/manage-dashboards/).

## 8. Membuat alert error

Alert memerlukan stream yang berisi data dan tujuan notifikasi. Menulis konfigurasi alert tidak membuktikan pengiriman berhasil; uji sampai pesan benar-benar diterima pada kanal uji yang disepakati.

### 8.1 Siapkan tujuan notifikasi

1. Buka **Alerts → Destinations** atau **Reliability → Notification Destinations**, sesuai UI.
2. Buat destination, misalnya `ops_error_webhook`.
3. Pilih kanal yang tersedia, misalnya Webhook/Slack/Email. Untuk webhook, isi URL endpoint notifikasi yang disediakan tim, metode yang diminta (umumnya POST), dan template payload yang sesuai penerima.
4. Jika UI membutuhkan template, buat pada **Templates / Destination Templates** dahulu. Gunakan template bawaan yang sesuai atau ikuti format penerima.
5. Jalankan pengujian jika tersedia. Email membutuhkan konfigurasi SMTP; Compose saat ini belum mendefinisikan SMTP.

Jangan mengisi URL aplikasi biasa sebagai webhook. Rahasiakan URL webhook/token dan hindari memasukkan seluruh payload request pengguna ke notifikasi. Panduan per kanal: [Alert Destinations](https://openobserve.ai/docs/user-guide/account-administration/management/alert-destinations/).

### 8.2 Contoh alert lonjakan error

Buka **Alerts → Add/New alert** atau **Reliability → All Alerts → New alert**. Gunakan mode **Scheduled** dan builder hitungan event agar tidak tertukar antara hitungan record dan jumlah baris hasil agregasi.

| Field | Nilai contoh |
| --- | --- |
| Name | `api_error_burst` |
| Organization / stream | `default` / `winston_logs`, tipe logs |
| Filter | `level = 'error'` |
| Kondisi | Jumlah event cocok `>= 5` |
| Look back / Period | 5 menit |
| Check every / Frequency | 1 menit |
| Cooldown / Silence | 10 menit |
| Destination | `ops_error_webhook` |

Makna: periksa setiap menit, cari minimal lima event error dalam lima menit terakhir. Jendela evaluasi saling bertumpang tindih; cooldown membatasi notifikasi berulang. Ini bukan lima request unik atau lima HTTP 500 kecuali filter/data Anda memang menjamin itu.

Tinjau preview jika tersedia, simpan, lalu periksa status evaluasi dan pengiriman. Hindari memakai query `COUNT(*)` lalu ambang **jumlah baris hasil >= 1** tanpa memahami mode alert: agregasi hitungan dapat menghasilkan satu baris walaupun nilainya nol. [Scheduled alerts](https://openobserve.ai/docs/user-guide/analytics/alerts/scheduled-alerts/).

### 8.3 Contoh alert khusus PostgreSQL

Buat alert kedua `postgres_permission_error`, dengan filter `level = 'error'` ditambah pesan penyebab mengandung `permission denied`, ambang `>= 1`, look back 5 menit, evaluasi setiap 1 menit, cooldown 10 menit. Field pesan penyebab wajib tersedia dan sesuai schema. Gunakan SQL jika builder versi Anda tidak mendukung filter substring tersebut.

Jika alert tidak berbunyi, cek data dalam look back, status aktif, ambang, cooldown, akun/izin, dan koneksi tujuan. Error lama yang baru dibackfill bisa berada di luar look back berdasarkan timestamp kejadian. Monitoring uptime atau pipeline mati memerlukan pemeriksaan terpisah; stream error yang sepi tidak cukup untuk membedakan sehat dari putusnya pengiriman.

## 9. Retensi, kapasitas, dan batas ingestion

Tiga pengaturan berbeda:

| Pengaturan | Fungsi |
| --- | --- |
| Rotasi/retensi Winston | Menyimpan/mengompres/menghapus file sumber backend |
| `ZO_INGEST_ALLOWED_UPTO=720` pada Compose | Batas umur event yang diterima saat ingestion, satuan jam: 30 hari |
| Retensi stream OpenObserve | Masa simpan data yang sudah diterima OpenObserve |

**Nilai 720 bukan retensi penyimpanan 30 hari.** Pipeline yang menerima backfill juga belum tentu mempunyai file sumber lengkap selama 30 hari; file dapat terkompresi atau terhapus lebih dahulu oleh logger.

Untuk mengatur retensi stream:

1. Buka **Streams → winston_logs → Settings / Configuration**.
2. Temukan **Data Retention (days)**.
3. Isi kebutuhan, misalnya `30`, setelah meninjau kebutuhan investigasi dan kapasitas.
4. Simpan. Penghapusan berjalan melalui proses background; perubahan tidak selalu langsung mengosongkan disk.
5. Pantau penggunaan disk dan rentang data yang masih dapat dicari. Retensi lebih pendek dapat menghapus riwayat; menambah retensi tidak mengembalikan data yang sudah terhapus.

Compose membaca retensi global dari `OPENOBSERVE_RETENTION_DAYS`. Template instalasi baru memberi contoh 30 hari; jika variabel tidak diisi, fallback Compose adalah 3650 hari. Untuk deployment yang sudah berjalan, tinjau retensi yang berlaku dan override stream sebelum mengubahnya; menurunkan nilai bisa menghapus riwayat. Rujukan: [retensi stream](https://openobserve.ai/docs/user-guide/data-processing/streams/stream-details/), [environment variables](https://openobserve.ai/docs/administration/configuration/environment-variables/).

## 10. Memeriksa container dan aliran log

Perintah berikut memakai Docker Compose v2 langsung. Periksa `docker context show`; jika deployment berada pada Docker Engine native, jalankan `export DOCKER_CONTEXT=default` di terminal tersebut. Untuk engine lain, pilih nama context yang sesuai dari `docker context ls`.

Jalankan dari folder deployment; ganti path contoh berikut sesuai lokasi instalasi:

```bash
cd /srv/OpenObserve
docker compose ps
```

Untuk membaca `LOG_DIR` dan `ZO_ROOT_USER_EMAIL` dari `.env`, memeriksa email pada environment container, serta membandingkan mount Vector dengan folder yang diharapkan, ikuti [cara memeriksa nilai environment](README.md#memeriksa-nilai-environment). `LOG_DIR` menjadi bind mount; email pada environment container belum tentu sama dengan akun root yang sudah tersimpan di database.

Log sistem pengirim dan penyimpan berbeda dari log error aplikasi di stream:

```bash
docker compose logs --since=30m --tail=100 vector
```

```bash
docker compose logs --since=30m --tail=100 openobserve
```

Untuk mengikuti kejadian baru, gunakan salah satu:

```bash
docker compose logs -f --tail=50 vector
```

```bash
docker compose logs -f --tail=50 openobserve
```

Tekan Ctrl+C untuk keluar dari tampilan log; ini tidak menghentikan service.

Periksa file yang terlihat dari container Vector tanpa menampilkan isinya:

```bash
docker compose exec vector sh -c 'ls -lh /var/log/winston/*.log /var/log/winston/*.log.[0-9]* 2>/dev/null'
```

Periksa konfigurasi Vector tanpa mengirim healthcheck sink, menggunakan CLI versi yang terpasang:

```bash
docker compose exec vector vector validate --no-environment /etc/vector/vector.toml
```

Validasi hanya membuktikan konfigurasi lolos pemeriksaan yang dijalankan; bukan bukti log sudah tersimpan. Perintah membutuhkan container Vector berjalan. Jika crash-loop, lihat log startup terlebih dahulu. [Validasi konfigurasi Vector](https://vector.dev/docs/administration/validating/).

Periksa disk dan penggunaan resource:

```bash
df -h
docker compose exec vector du -sh /var/lib/vector
docker compose stats --no-stream
```

Periksa penggunaan `OPENOBSERVE_DATA_DIR` pada host sesuai path aktual dalam `.env`; jangan menganggap folder `oo-data` lokal adalah storage aktif. Perintah `du` di atas mengukur checkpoint/buffer Vector melalui mount yang benar.

Jika ingin menguji pipeline, gunakan satu operasi aplikasi yang terkontrol dan memang menghasilkan log, atau fixture terpisah pada lingkungan uji. Jangan sengaja merusak production atau menambahkan error palsu ke file produksi hanya untuk menguji alert.

### Keterbatasan keandalan saat ini

Vector kini memakai checkpoint persisten, disk buffer 512 MiB (dapat diatur), acknowledgements pada sink, serta backpressure saat antrean penuh. Uji mock mencakup HTTP 503 dan forced restart. Pengiriman tetap at least once; retry bisa menduplikasi event, dan rotasi sumber/penolakan ingestion masih perlu dipantau. Jangan menghapus VECTOR_DATA_DIR: antrean belum terkirim dan checkpoint ada di sana. [File source](https://vector.dev/docs/reference/configuration/sources/file/), [HTTP sink](https://vector.dev/docs/reference/configuration/sinks/http/).

## 11. Backup, update, dan pemulihan

### 11.1 Apa yang dicadangkan

- `OPENOBSERVE_DATA_DIR`: data/configuration OpenObserve yang aktif; bisa menunjuk path deployment lama.
- `VECTOR_DATA_DIR`: checkpoint dan disk buffer event belum terkirim; bukan salinan lengkap log sumber.
- [Compose](docker-compose.yml), [Vector config](vector.toml), `.env` yang disimpan aman, serta file log sumber jika dibutuhkan untuk recovery.
- Ekspor dashboard/alert jika fitur versi menyediakan ekspor. Konfigurasi ekspor tidak menggantikan backup storage.

Untuk snapshot file yang konsisten, jalankan helper dari folder deployment:

```bash
python3 scripts/backup-state.py
```

Helper memakai Docker CLI dan context yang sama dengan `docker compose` pada terminal Anda. Ia membaca path storage yang sudah dirender Compose (tanpa mencetak credentials), menghentikan sementara container yang sedang berjalan, mencadangkan storage aktif dan konfigurasi, lalu menyalakan kembali container yang sebelumnya aktif. Dengan demikian path absolut deployment lama tetap dicadangkan dengan benar, bukan salinan `oo-data` lokal yang belum tentu aktif.

Hasil disimpan pada `state-backups/<waktu-UTC>/state.tar.gz`, dengan direktori mode 700 dan arsip mode 600. Helper memakai image Vector yang tersedia dan tidak memerlukan shell pada image OpenObserve. Backup memerlukan jeda monitoring; pastikan log sumber bertahan selama jeda sebelum terkompresi/terhapus.

Arsip memuat credentials dan log. Simpan salinan di lokasi backup terpisah; salinan pada disk yang sama belum melindungi dari kerusakan disk. Jangan menambahkan `state-backups` ke Git atau membagikan arsip untuk troubleshooting. Jika backup gagal, jangan menganggap arsip valid; periksa error dan pastikan service yang sebelumnya aktif sudah berjalan kembali.

### 11.2 Update manual

Image saat ini dipin pada tag tertentu di Compose. `docker compose pull` saja tidak mengganti tag ke rilis terbaru.

1. Baca catatan rilis dan jalur upgrade resmi; buat backup state/config.
2. Ubah `OPENOBSERVE_IMAGE` / `VECTOR_IMAGE` pada `.env` secara sengaja.
3. Jalankan:

   ```bash
   docker compose pull
   docker compose up -d
   docker compose ps
   ```

4. Periksa log, ingestion baru, pencarian lama, dashboard, dan pengiriman alert uji.

Rollback tidak selalu cukup dengan mengganti tag lama jika format data/config telah dimigrasi. Uji pemulihan snapshot pada folder/environment terpisah dan versi yang sesuai; jangan menimpa storage aktif. [Rilis OpenObserve](https://github.com/openobserve/openobserve/releases), [rilis Vector](https://vector.dev/releases/).

## 12. Troubleshooting pencarian dan pipeline

Untuk `.env` atau `LOG_DIR` yang belum diterapkan, ikuti [pemeriksaan context, konfigurasi efektif, dan mount pada README](README.md#perubahan-environment-atau-folder-log-belum-diterapkan). Perubahan environment memerlukan recreate container pada engine yang benar; rebuild image tidak diperlukan. `docker compose restart` saja tidak menerapkan environment baru.

| Gejala | Pemeriksaan dan tindakan |
| --- | --- |
| Port `5080` sudah dipakai tetapi `docker compose ps` kosong | Gunakan `ps -a` dan bandingkan engine `default`/`desktop-linux`. Container aktif dapat berada di engine lain; lihat [langkah konflik port pada README](README.md#port-5080-sudah-digunakan-dan-daftar-container-kosong) |
| UI tidak terbuka | `docker compose ps`, port host, konflik port, log OpenObserve, alamat browser. Compose memakai HTTP lokal, bukan HTTPS langsung |
| Stream tidak ada | Organization `default`, ingestion pertama, mount `LOG_DIR`, file `.log`, parsing, dan autentikasi sink |
| Hasil kosong | Hapus filter, pakai baseline, cocokkan tanggal asli log/timezone; perluas rentang bertahap |
| Home Events 0 tetapi Logs ada | Statistik ringkasan dapat terlambat; verifikasi langsung di Logs |
| Log terbaru tidak muncul | Periksa apakah file sumber benar-benar bertambah, Vector sehat, status HTTP sink, disk, dan jam sistem |
| `LOG_DIR` masih menunjuk folder lama | Bandingkan mount container berjalan dengan hasil render Compose; periksa apakah `default` dan `desktop-linux` menunjuk deployment berbeda |
| Sumber sudah diganti tetapi label masih lama | Ubah `LOG_SERVICE` sesuai aplikasi dan recreate Vector; data historis tetap memakai label lama. Lihat [penjelasan label/sumber](README.md#sumber-log-berubah-tetapi-label-atau-hasil-pencarian-masih-lama) |
| Email root lama tetap dipakai | Akun root sudah tersimpan; mengubah `.env` tidak menggantinya. Ikuti [prosedur root](README.md#email-atau-password-root-masih-menggunakan-nilai-lama) |
| Keyword tidak ditemukan | Penyebab mungkin di field error, bukan `message`; `match_all` hanya mencari field full-text. Cari substring di field yang benar |
| `Field not found` | Salin nama dari schema; periksa flatten, ejaan, kapitalisasi, dan apakah field pernah diingest |
| Query SQL dianggap filter / syntax error | Cocokkan SQL Mode; gunakan kutip ganda untuk nama kolom dan tunggal untuk nilai teks |
| Hanya 4xx padahal mencari server error | Level logger bukan status HTTP; gunakan filter status 500–599 jika field tersedia |
| `401` dari sink | Periksa akun ingestion serta credentials efektif, interpolasi env, dan akses organisasi. Jika root baru diubah di `.env`, akun tersimpan mungkin belum diperbarui; lihat [troubleshooting root](README.md#email-atau-password-root-masih-menggunakan-nilai-lama). Jangan menampilkan secret saat mengirim log |
| `400` / `429` / `5xx` dari ingestion | Baca respons server: format/tipe field, ukuran batch, batas umur event, rate limit, atau kondisi server; periksa retry/buffer |
| `Too old data` | `ZO_INGEST_ALLOWED_UPTO` menolak umur event. Tinjau backfill dan timezone; jangan mengubah tanggal kejadian untuk melewati batas |
| Timestamp bergeser 7 jam | Asumsi Asia/Jakarta tidak sesuai timestamp sumber atau timezone tampilan; periksa keduanya |
| Log polos/multiline tidak terbaca benar | Pipeline mengharapkan JSON per baris. Lihat error remap; jangan menganggap semua data gagal parse pasti tersimpan dengan struktur yang benar |
| Duplikasi setelah restart/recreate | Periksa persistensi checkpoint, replay file, dan apakah data/checkpoint dipulihkan dari snapshot yang sejalan |
| File `.gz` hilang dari hasil | `.gz` sengaja dikecualikan untuk mencegah replay setelah kompresi; perlu backfill terpisah dengan pengendalian duplikasi |
| Alert tidak terkirim | Query pada look back, kondisi, status alert, cooldown, tujuan notifikasi, SMTP/webhook, dan log delivery |
| Disk tetap penuh setelah retensi diubah | Penghapusan background belum selesai atau ada file/buffer lain; periksa kapasitas. Jangan langsung menghapus `oo-data` |

Masalah yang sudah dicatat khusus deployment—Docker Desktop file sharing, config Vector, `merge!`, fingerprint inode, dan image OpenObserve tanpa shell—tersedia pada [troubleshooting README](README.md#troubleshooting). Remap dapat menangani event gagal berbeda sesuai jenis error dan opsi versi; baca log serta [dokumentasi remap](https://vector.dev/docs/reference/configuration/transforms/remap/) sebelum mengubah perilaku drop/reroute.

## 13. Rutinitas operasional dan rujukan

| Waktu | Kegiatan |
| --- | --- |
| Harian | Periksa container/disk, error terbaru, lonjakan penyebab, dan pengiriman alert |
| Saat insiden | Catat Absolute time + timezone, jalankan baseline, periksa pesan penyebab/stack dan korelasi |
| Setelah perbaikan | Uji operasi yang sebelumnya gagal dan periksa jendela baru; bedakan log lama dari kejadian baru |
| Setelah deployment | Periksa apakah schema/format timestamp berubah dan query/alert masih valid |
| Berkala | Uji backup/recovery, tinjau retensi, akses akun, dan format log agar tidak menyimpan secret |

Rujukan utama: [Logs UI](https://openobserve.ai/docs/user-guide/data-exploration/logs/logs/), [SQL](https://openobserve.ai/docs/reference/sql-reference/), [Search Around](https://openobserve.ai/docs/user-guide/data-exploration/logs/search-around/), [Streams](https://openobserve.ai/docs/user-guide/data-processing/streams/stream-details/), [Alerts](https://openobserve.ai/docs/user-guide/analytics/alerts/), [Dashboard](https://openobserve.ai/docs/user-guide/analytics/dashboards/dashboards-in-openobserve/).

**Batas pemeriksaan:** parser diuji dengan tujuh fixture sintetis dan pipeline diuji terisolasi untuk rotasi, parse error, HTTP 503, serta forced restart. Pengujian mock tidak mengirim data sintetis ke stream aplikasi. Query UI dan pengiriman alert tetap perlu diuji pada schema dan versi instance Anda; contoh di panduan bukan jaminan semua fitur UI tersedia.
