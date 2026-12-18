# Contoh Pencarian dan SQL OpenObserve

Gunakan organization `default`, stream `winston_logs`, serta rentang waktu yang mencakup kejadian. [Panduan membuka Logs](PANDUAN-PENGGUNAAN.md#2-cek-error-terbaru-langkah-demi-langkah).

## 1. Aturan sebelum menyalin query

- **SQL Mode mati:** tempel filter saja, misalnya `level = 'error'`.
- **SQL Mode aktif:** tempel seluruh `SELECT ... FROM ...`.
- Nama stream/kolom memakai kutip ganda bila diperlukan; nilai teks memakai kutip tunggal.
- Rentang waktu UI tetap berlaku untuk seluruh contoh; memperbesar `LIMIT` tidak memperluas waktu.
- Contoh field optional harus disesuaikan dengan **Fields / Stream Schema**. Jangan mengubah pipeline hanya agar cocok dengan nama contoh.

| Nama contoh dalam SQL di bawah | Maksud |
| --- | --- |
| `"error_message"` | Pesan penyebab, misalnya field sumber `error.message` |
| `"error_name"` | Nama/jenis error |
| `"error_stack"` | Stack trace |
| `"status_code"` | Status HTTP numerik; sesuaikan jika bernama `statuscode` / `statusCode` pada riwayat lama |
| `"request_url"` | URL request |
| `"request_method"` | HTTP method |
| `"request_user_id"` | User ID, jika dicatat |
| `"request_id"` | ID request, hanya jika aplikasi benar-benar mencatatnya |

Parser bawaan menyediakan nama canonical di tabel di atas untuk record baru, jika nilai sumber tersedia. Riwayat lama tidak diubah. Jika schema historis menampilkan `error.message`, ganti `"error_message"` menjadi `"error.message"`. Jika tidak ada kolom tersebut, periksa detail JSON dan schema dahulu. Field yang tidak ada menyebabkan error query, bukan otomatis diabaikan. [Cara memeriksa field](PANDUAN-PENGGUNAAN.md#42-periksa-nama-field-setelah-ingestion).

## 2. Query dasar

### 2.1 Baseline: lihat record terbaru tanpa filter

```sql
SELECT *
FROM "winston_logs"
ORDER BY _timestamp DESC
LIMIT 20
```

Gunakan ini untuk mengetahui record dan nama kolom yang benar sebelum menambahkan syarat lain.

### 2.2 Semua event level error

Filter non-SQL:

```sql
level = 'error'
```

SQL lengkap:

```sql
SELECT _timestamp, level, message
FROM "winston_logs"
WHERE level = 'error'
ORDER BY _timestamp DESC
LIMIT 100
```

### 2.3 Pesan umum mengandung kata tertentu

```sql
SELECT *
FROM "winston_logs"
WHERE str_match_ignore_case(message, 'timeout')
ORDER BY _timestamp DESC
LIMIT 100
```

Ini mencari pada `message` saja. Jika pesan umum selalu `API Error`, gunakan field penyebab pada bagian 3. `str_match_ignore_case` mencari substring tanpa membedakan huruf besar/kecil; `str_match` membedakannya.

### 2.4 Pencarian kata melalui full-text

```sql
SELECT *
FROM "winston_logs"
WHERE match_all('timeout')
ORDER BY _timestamp DESC
LIMIT 100
```

`match_all` hanya mencari field yang masuk konfigurasi full-text, bukan seluruh JSON secara otomatis. Nol hasil bukan bukti tidak ada kata itu pada kolom lain. Gunakan pencarian langsung pada field untuk memastikan. [Fungsi pencarian OpenObserve](https://openobserve.ai/docs/reference/sql-reference/).

## 3. Query investigasi dengan field optional

**Pastikan nama dan tipe field sesuai schema sebelum menjalankan semua contoh berikut.** Nama endpoint, user, dan request ID di sini hanya ilustrasi.

### 3.1 PostgreSQL permission denied

```sql
SELECT *
FROM "winston_logs"
WHERE level = 'error'
  AND str_match_ignore_case("error_message", 'permission denied')
ORDER BY _timestamp DESC
LIMIT 100
```

### 3.2 Gagal autentikasi PostgreSQL atau koneksi ditolak

```sql
SELECT *
FROM "winston_logs"
WHERE str_match_ignore_case("error_message", 'password authentication failed')
   OR str_match_ignore_case("error_message", 'connection refused')
ORDER BY _timestamp DESC
LIMIT 100
```

Baca pesan lengkap untuk membedakan kredensial, alamat/port, dan hak akses. Ketiganya bukan masalah yang sama.

### 3.3 Timeout atau koneksi terputus

```sql
SELECT *
FROM "winston_logs"
WHERE str_match_ignore_case("error_message", 'timeout')
   OR str_match_ignore_case("error_message", 'ETIMEDOUT')
   OR str_match_ignore_case("error_message", 'ECONNRESET')
ORDER BY _timestamp DESC
LIMIT 100
```

### 3.4 Jenis error tertentu

```sql
SELECT *
FROM "winston_logs"
WHERE "error_name" = 'SequelizeDatabaseError'
ORDER BY _timestamp DESC
LIMIT 100
```

### 3.5 HTTP 500–599

Jika kolom status bertipe angka:

```sql
SELECT *
FROM "winston_logs"
WHERE "status_code" >= 500
  AND "status_code" < 600
ORDER BY _timestamp DESC
LIMIT 100
```

Jika kolom berjenis teks, sesuaikan tipe/filter; untuk memeriksa satu status secara cepat gunakan `"status_code" = '500'`. Jangan menganggap `level = 'error'` setara dengan status 5xx.

### 3.6 Kegagalan autentikasi/otorisasi HTTP

Untuk status numerik:

```sql
SELECT *
FROM "winston_logs"
WHERE "status_code" IN (401, 403)
ORDER BY _timestamp DESC
LIMIT 100
```

HTTP 401/403 berbeda dari pesan autentikasi/kewenangan PostgreSQL pada bagian 3.2.

### 3.7 Endpoint dan method tertentu

```sql
SELECT *
FROM "winston_logs"
WHERE "request_method" = 'POST'
  AND str_match("request_url", '/api/bookings')
ORDER BY _timestamp DESC
LIMIT 100
```

Substring juga cocok dengan subpath/query string. Gunakan `"request_url" = '/api/bookings'` jika butuh kecocokan persis dan format URL sumber sudah diketahui.

### 3.8 Satu user atau satu request

```sql
SELECT *
FROM "winston_logs"
WHERE "request_user_id" = 'example-user-001'
ORDER BY _timestamp ASC
LIMIT 200
```

Hanya jika request ID memang tersedia:

```sql
SELECT *
FROM "winston_logs"
WHERE "request_id" = 'example-request-001'
ORDER BY _timestamp ASC
LIMIT 200
```

User ID dapat berupa angka pada aplikasi lain; cocokkan tipe. Jangan menciptakan korelasi dengan menganggap semua error satu user berasal dari satu request.

### 3.9 Cari lokasi pada stack trace

```sql
SELECT _timestamp, message, "error_message", "error_stack"
FROM "winston_logs"
WHERE str_match_ignore_case("error_stack", 'booking.service')
ORDER BY _timestamp DESC
LIMIT 100
```

Ganti kata pencarian dengan nama file/fungsi yang benar-benar ditemukan pada stack aplikasi.

### 3.10 Filter gabungan dan pengecualian

```sql
SELECT *
FROM "winston_logs"
WHERE level = 'error'
  AND (
    str_match_ignore_case("error_message", 'permission denied')
    OR str_match_ignore_case("error_message", 'timeout')
  )
  AND "request_url" IS NOT NULL
  AND NOT str_match("request_url", '/health')
ORDER BY _timestamp DESC
LIMIT 100
```

Gunakan tanda kurung untuk logika `AND`/`OR`. Kondisi pada field `NULL` dapat mengecualikan record; jangan menambah pengecualian sebelum memastikan filter dasar sudah benar. [Contoh query resmi](https://openobserve.ai/docs/user-guide/data-exploration/example-queries/).

## 4. Query agregasi untuk tren dan dashboard

Semua hitungan mengikuti rentang waktu UI. Hitungan event bukan request unik dan bukan persentase error seluruh traffic.

### 4.1 Total event error

```sql
SELECT COUNT(*) AS error_count
FROM "winston_logs"
WHERE level = 'error'
```

### 4.2 Error per lima menit

```sql
SELECT histogram(_timestamp, '5 minutes') AS bucket,
       COUNT(*) AS error_count
FROM "winston_logs"
WHERE level = 'error'
GROUP BY bucket
ORDER BY bucket ASC
```

Durasi bucket dibuat eksplisit. Interval yang tidak memiliki event dapat tidak muncul sebagai baris; jangan menafsirkan celah sebagai bukti pipeline sehat. [Fungsi histogram](https://openobserve.ai/docs/reference/sql-reference/).

### 4.3 Penyebab error terbanyak

```sql
SELECT "error_message", COUNT(*) AS error_count
FROM "winston_logs"
WHERE level = 'error'
  AND "error_message" IS NOT NULL
GROUP BY "error_message"
ORDER BY error_count DESC
LIMIT 20
```

Pesan dengan ID/timestamp dinamis dapat terpisah menjadi banyak grup. Untuk ringkasan stabil, coba kelompokkan `"error_name"` atau field kode error yang tersedia.

### 4.4 Endpoint dengan event error terbanyak

```sql
SELECT "request_method", "request_url", COUNT(*) AS error_count
FROM "winston_logs"
WHERE level = 'error'
  AND "request_url" IS NOT NULL
GROUP BY "request_method", "request_url"
ORDER BY error_count DESC
LIMIT 20
```

URL yang mengandung ID/query string dapat memecah satu endpoint menjadi banyak grup. Jika aplikasi menyediakan route template seperti `/bookings/:id`, gunakan field itu untuk agregasi, bukan menganggap semua URL berbeda adalah endpoint berbeda.

### 4.5 Distribusi status HTTP

```sql
SELECT "status_code", COUNT(*) AS event_count
FROM "winston_logs"
WHERE "status_code" IS NOT NULL
GROUP BY "status_code"
ORDER BY event_count DESC
```

## 5. Memantau parser dan sumber aplikasi

Record yang gagal diparse memiliki level `unknown`, jadi tidak ditemukan dengan filter `level = 'error'` saja.

```sql
SELECT *
FROM "winston_logs"
WHERE parse_error = true OR timestamp_parse_error = true
ORDER BY _timestamp DESC
LIMIT 100
```

Untuk hanya event aplikasi contoh `RESTful-API` yang diberi label pipeline ini:

```sql
SELECT *
FROM "winston_logs"
WHERE service = 'restful-api'
  AND environment = 'local'
ORDER BY _timestamp DESC
LIMIT 100
```

Ubah nilai `service` dan `environment` sesuai `LOG_SERVICE` dan `LOG_ENVIRONMENT` pada `.env`. Filter service tidak akan memilih riwayat lama yang belum memiliki label. Field flag juga baru ada pada data hasil pipeline baru; jika belum pernah teringest, periksa schema sebelum menjalankan query.

## 6. Query kosong atau gagal: urutan pemeriksaan

1. Pilih organization/stream dan rentang waktu yang benar.
2. Jalankan baseline bagian 2.1 tanpa filter.
3. Jika record muncul, periksa nama dan tipe field.
4. Tambahkan satu kondisi, jalankan, baru tambahkan kondisi berikutnya.
5. Bila hanya `match_all` yang kosong, periksa konfigurasi full-text; coba field substring.
6. Jika field tidak ada, sesuaikan nama dengan schema. Memakai `IS NULL` pada kolom yang sama sekali belum ada tidak selalu menghindari error schema.
7. Jika agregasi dipakai untuk alert, pastikan ambang mengevaluasi **nilai hitungan**, bukan sekadar jumlah baris hasil.

[Troubleshooting lengkap](PANDUAN-PENGGUNAAN.md#12-troubleshooting-pencarian-dan-pipeline), [referensi SQL](https://openobserve.ai/docs/reference/sql-reference/), [Search API](https://openobserve.ai/docs/reference/api/search/search/).

Contoh disusun sebagai panduan adaptasi untuk aplikasi Anda. Menyalin dokumen ini tidak menjalankan query atau mengubah indeks/stream secara otomatis.
