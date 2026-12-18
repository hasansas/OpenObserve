# OpenObserve: Setup Global untuk Log Aplikasi

**Ditinjau: 18 Desember 2026.** Setup umum untuk mengirim log aplikasi ke OpenObserve melalui Vector, dengan checkpoint, buffer disk, penanganan rotasi, dan field pencarian yang konsisten. Contoh menggunakan aplikasi bernama `RESTful-API` dengan log JSON per baris, seperti keluaran Winston. Sesuaikan lokasi log dan label melalui `.env` untuk aplikasi Anda.

| Kebutuhan | Dokumentasi |
| --- | --- |
| Instalasi, konfigurasi, validasi, dan update | README ini |
| Membaca `LOG_DIR`, email root, dan nilai container | [Memeriksa nilai environment](#memeriksa-nilai-environment) |
| Cek/cari error, baca stack, investigasi, dashboard, alert | [PANDUAN-PENGGUNAAN.md](PANDUAN-PENGGUNAAN.md) |
| SQL dan filter siap adaptasi | [CONTOH-QUERY.md](CONTOH-QUERY.md) |

**Cek error:** buka [UI lokal](http://localhost:5080/) jika port default → organization `default` → Logs → stream `winston_logs` → Last 1 hour → filter `level = 'error'` → Run query. Untuk membatasi hasil ke aplikasi contoh, tambahkan `service = 'restful-api'`; gunakan nilai `LOG_SERVICE` aplikasi Anda.

## Alur dan cakupan

```mermaid
flowchart LR
    A[File Winston .log / .log.N] --> B[Vector: JSON dan timestamp]
    B --> C[Label service dan field scalar]
    C --> D[Buffer disk persisten]
    D --> E[OpenObserve: default / winston_logs]
    E --> F[Logs, dashboard, alert]
```

- Level yang terkumpul mengikuti konfigurasi logger aplikasi. Jika logger hanya menulis `error`, level `warn`/`info` dan request sukses tidak tersedia. Vector membaca seluruh baris pada file yang cocok; setup ini tidak mengumpulkan metrik atau traces.
- Vector membaca `.log` dan `.log.N` yang belum dikompresi. `.gz` sengaja dikecualikan dari pemantauan otomatis untuk menghindari replay saat inode berubah setelah kompresi; backfill arsip perlu ditinjau terpisah.
- File sumber dipasang read-only. Mengubah `LOG_DIR` tidak menghapus file sumber atau data lama OpenObserve.
- Checkpoint dan disk buffer berada pada `VECTOR_DATA_DIR`. Antrean memakai disk 512 MiB secara default dan menahan pembacaan saat penuh; file sumber masih dapat berotasi ketika ada backlog.
- HTTP sink mengaktifkan acknowledgements. Tetap perlakukan pengiriman sebagai **at least once**: retry/recovery dapat menghasilkan duplikasi, bukan jaminan exactly once atau nol kehilangan dalam semua kondisi.
- JSON rusak dipertahankan sebagai `raw_log` dan ditandai `parse_error=true`, bukan diberi level error aplikasi palsu. Timestamp bermasalah memakai waktu penerimaan dengan `timestamp_parse_error=true`.

## Setup baru

Gunakan Docker Compose v2. Pilih engine sesuai [panduan Docker context](#docker-context-dan-deployment-yang-sudah-ada) sebelum startup, lalu jalankan dari folder ini:

```bash
cp .env.example .env
```

Isi `.env`, terutama `LOG_DIR` dan credentials root. File contoh sengaja membiarkan password kosong. Atur password kuat sebelum startup; jangan menimpa `.env` instalasi yang sudah berjalan.

Contoh pengaturan sumber aplikasi:

```dotenv
LOG_DIR=/srv/RESTful-API/logs
LOG_SERVICE=restful-api
LOG_ENVIRONMENT=production
LOG_TIMEZONE=Asia/Jakarta
```

Ganti `LOG_DIR` dengan path absolut folder log aplikasi pada host Docker. `RESTful-API` dan `restful-api` adalah nama contoh; gunakan nama aplikasi yang sesuai. Pilih `LOG_ENVIRONMENT` dan `LOG_TIMEZONE` berdasarkan lingkungan dan timestamp log sumber.

Konfigurasi bawaan membaca **satu folder aplikasi per file source**, bukan otomatis semua aplikasi pada host. Untuk memakai setup pada aplikasi lain, sesuaikan variabel di atas. Mengumpulkan beberapa aplikasi sekaligus membutuhkan source/mount dan label terpisah pada Vector agar identitas setiap aplikasi tetap benar.

```bash
mkdir -p oo-data vector-data
chmod 600 .env
docker compose config --quiet
docker compose up -d
docker compose ps
```

`LOG_DIR` harus sudah ada. Bind mount memakai `create_host_path: false` agar typo tidak diam-diam membuat folder kosong atau membuat `vector.toml` menjadi direktori.

UI default adalah [http://localhost:5080/](http://localhost:5080/). Host binding default `127.0.0.1` membatasi akses melalui interface loopback; akses remote memerlukan deployment jaringan/reverse proxy yang sesuai. HTTP internal Vector memakai nama service `openobserve` dan port container `5080`, terpisah dari port host.

### Docker context dan deployment yang sudah ada

Gunakan **`docker compose`** langsung dari folder deployment. Docker CLI memakai context aktif atau nilai `DOCKER_CONTEXT` yang diekspor pada terminal. Periksa engine tujuan sebelum menjalankan layanan:

```bash
docker context show
docker context ls
```

Jika deployment berada pada Docker Engine native, pilih context untuk sesi terminal tersebut:

```bash
export DOCKER_CONTEXT=default
```

Setelah memilih engine yang sesuai, jalankan:

```bash
docker compose ps
docker compose logs --tail=100 vector
```

Untuk Docker Desktop di Linux, gunakan `export DOCKER_CONTEXT=desktop-linux` jika context tersebut tersedia, lalu atur File Sharing untuk seluruh bind mount. Nama context dapat diperiksa dengan `docker context ls`. Jalankan `export` pada setiap terminal baru yang memerlukannya; menulis `DOCKER_CONTEXT` hanya di file `.env` Compose tidak memilih engine untuk Docker CLI. Jangan menjalankan deployment yang sama pada kedua engine tanpa rencana storage/port terpisah.

Untuk deployment yang sudah berjalan, pertahankan path storage dan checkpoint yang digunakan container saat ini melalui `.env`. File lokal `oo-data` yang kebetulan ada belum tentu storage aktif. Mengganti path ke `./oo-data` dapat membuka instance dengan data/akun berbeda.

Untuk migrasi lokasi, hentikan layanan, buat snapshot konsisten, salin data dengan ownership yang benar, lalu ubah path dan verifikasi. Lihat [backup dan pemulihan](PANDUAN-PENGGUNAAN.md#11-backup-update-dan-pemulihan).

## Configuration

Konfigurasi deployment ada di [.env.example](.env.example); rahasia aktual disimpan pada `.env` yang diabaikan Git.

| Variabel | Fungsi / default |
| --- | --- |
| `COMPOSE_PROJECT_NAME` | Identitas project Compose; `openobserve` |
| `LOG_DIR` | Path absolut direktori log aplikasi yang sudah ada |
| `LOG_SERVICE` | Label aplikasi, misalnya `restful-api` |
| `LOG_ENVIRONMENT` | Label lingkungan, misalnya `local` atau `production`; bukan deteksi otomatis NODE_ENV |
| `LOG_TIMEZONE` | Timezone timestamp tanpa offset; `Asia/Jakarta` |
| `OPENOBSERVE_IMAGE`, `VECTOR_IMAGE` | Image dipin; `v1.1.1` dan `0.59.0-alpine` |
| `OPENOBSERVE_CONTAINER_NAME`, `VECTOR_CONTAINER_NAME` | Nama container; `openobserve`, `vector` |
| `RESTART_POLICY` | `unless-stopped` |
| `OPENOBSERVE_HOST`, `OPENOBSERVE_PORT` | Interface/port host; `127.0.0.1:5080` |
| `ZO_ROOT_USER_EMAIL`, `ZO_ROOT_USER_PASSWORD` | Credentials bootstrap root; wajib diisi |
| `OPENOBSERVE_INGEST_USER`, `OPENOBSERVE_INGEST_PASSWORD` | Isi keduanya untuk akun ingestion terpisah yang sudah dibuat di OpenObserve; jika kosong fallback ke root untuk kompatibilitas |
| `OPENOBSERVE_ORG`, `OPENOBSERVE_STREAM` | Tujuan ingestion; `default` / `winston_logs`; organisasi harus tersedia dan akun memiliki izin |
| `OPENOBSERVE_DATA_DIR` | Storage OpenObserve; instalasi baru `./oo-data` |
| `VECTOR_DATA_DIR` | Checkpoint **dan buffer disk**; instalasi baru `./vector-data` |
| `OPENOBSERVE_INGEST_MAX_AGE_HOURS` | Batas umur event saat diterima; 720 jam |
| `OPENOBSERVE_RETENTION_DAYS` | Retensi global data tersimpan; stream dapat mempunyai override |
| `OPENOBSERVE_TELEMETRY` | Telemetry produk; default `false` |
| `VECTOR_BUFFER_MAX_BYTES` | Maksimal buffer; 536870912 (512 MiB), minimal 268435488 |
| `VECTOR_MAX_LINE_BYTES` | Batas satu baris; 1048576 (1 MiB) |
| `VECTOR_IGNORE_CHECKPOINTS` | Normalnya `false`; `true` hanya untuk replay terencana dan dapat menduplikasi log |
| `VECTOR_BATCH_MAX_BYTES` | Batas batch; 1048576 |
| `VECTOR_BATCH_TIMEOUT_SECS` | Batas tunggu pengiriman batch; 1 detik |
| `VECTOR_REQUEST_TIMEOUT_SECS` | Timeout request sink; 30 detik |
| `DOCKER_LOG_MAX_SIZE`, `DOCKER_LOG_MAX_FILES` | Rotasi log Docker sendiri; `10m`, `3` |

Retensi 30 hari dalam contoh ditujukan untuk **instalasi baru**. Jika variabel retensi tidak diisi, Compose memakai fallback 3650 hari. Untuk instalasi yang sudah berjalan, pertahankan nilai yang berlaku sampai kebutuhan riwayat dan kapasitas ditinjau; tinjau juga override retensi stream sebelum memperpendeknya. **720 jam ingestion bukan retensi penyimpanan.** [Konfigurasi OpenObserve](https://openobserve.ai/docs/administration/configuration/environment-variables/).

Perubahan variabel `.env` diterapkan melalui `docker compose up -d`, bukan sekadar restart. Mengubah root credentials tidak otomatis menjadi prosedur reset akun yang sudah tersimpan. Untuk production, sediakan akun ingestion dengan izin yang diperlukan, lalu isi kedua variabel ingestion; setup tidak otomatis membuat akun baru.

Jika nilai baru belum terlihat, ikuti [troubleshooting perubahan `.env` dan `LOG_DIR`](#perubahan-environment-atau-folder-log-belum-diterapkan). Untuk mengganti akun root yang sudah tersimpan, lihat [prosedur reset root](#email-atau-password-root-masih-menggunakan-nilai-lama).

## Memeriksa nilai environment

Jalankan dari folder deployment dan gunakan Docker context yang benar. Ada tiga nilai yang perlu dibedakan: isi file `.env`, konfigurasi efektif hasil render Compose, dan konfigurasi container yang sudah dibuat. Nilainya dapat berbeda jika ada override terminal atau container belum dibuat ulang.

### Membaca nilai dari file `.env`

Untuk menampilkan hanya `LOG_DIR` dan `ZO_ROOT_USER_EMAIL`:

```bash
grep -E '^(LOG_DIR|ZO_ROOT_USER_EMAIL)=' .env
```

Perintah ini membaca isi file, bukan environment container atau akun yang tersimpan di database. Untuk memeriksa hasil render Compose dan override terminal, lihat [pemeriksaan konfigurasi efektif](#2-periksa-konfigurasi-efektif-dan-mount-container).

### Membaca email root dari container

Pastikan container tersedia pada context/project yang dipilih:

```bash
docker context show
docker compose ps
```

Tampilkan hanya variabel email root dari container OpenObserve:

```bash
docker inspect "$(docker compose ps -q openobserve)" \
  --format '{{range .Config.Env}}{{println .}}{{end}}' |
  grep '^ZO_ROOT_USER_EMAIL='
```

Hasil ini menunjukkan environment saat container dibuat. Nilai tersebut belum membuktikan bahwa email akun root di database sudah berubah; baca [troubleshooting akun root](#email-atau-password-root-masih-menggunakan-nilai-lama) jika login masih memakai email lama. Image OpenObserve yang minimal tidak menyediakan `printenv`, sehingga pemeriksaan memakai `docker inspect` dengan filter.

### Membaca folder log dan label Vector yang sedang berjalan

**`LOG_DIR` dipakai sebagai bind mount**, bukan diteruskan sebagai environment variable di dalam container Vector. Untuk melihat folder sumber yang benar-benar dipasang:

```bash
docker inspect "$(docker compose ps -q vector)" \
  --format '{{range .Mounts}}{{if eq .Destination "/var/log/winston"}}{{.Source}}{{end}}{{end}}'
```

Bandingkan output dengan `LOG_DIR` dalam `.env`. Untuk melihat label dan timezone Vector:

```bash
docker compose exec vector printenv LOG_SERVICE LOG_ENVIRONMENT LOG_TIMEZONE
```

Jika `docker compose ps -q` tidak menghasilkan ID, periksa `docker compose ps -a`, nama service, dan context/project sebelum menjalankan `docker inspect`. Jika nilai file dan container berbeda, ikuti [langkah penerapan ulang environment](#perubahan-environment-atau-folder-log-belum-diterapkan). Gunakan filter pada contoh di atas agar password dan secret tidak ikut ditampilkan.

## Timestamp dan field pencarian

Parser menerima format Winston `YYYY-MM-DD HH:mm:ss`, variasi dengan pecahan detik, serta RFC3339/ISO dengan timezone. Format tanpa offset memakai `LOG_TIMEZONE`; format dengan offset memakai offset pada record. Waktu penerimaan disimpan terpisah pada `pipeline_received_at`.

Field scalar yang disediakan untuk record baru jika nilai sumber tersedia:

```text
service, environment, status_code
error_name, error_message, error_stack
request_method, request_url, request_user_id, request_id
log_file, source_host, file_offset
parse_error, timestamp_parse_error, timestamp_source
```

Objek asli `error`/`request` tetap disertakan. `request_id` hanya tersedia jika logger sumber mencatatnya; setup tidak membuat ID korelasi palsu. Data historis tidak diberi label/kolom baru secara retroaktif. [Contoh query](CONTOH-QUERY.md).

## Validasi dan pengujian

Validasi pipeline tanpa membaca log sumber atau memeriksa endpoint:

```bash
docker compose run --rm --no-deps vector validate --no-environment /etc/vector/vector.toml
```

Uji tujuh fixture transform, tanpa mengirim event:

```bash
docker compose run --rm --no-deps vector test /etc/vector/vector.toml /etc/vector/vector-tests.toml
```

Uji rotasi, error parsing, format batch JSON array, HTTP 503, dan pemulihan buffer setelah forced restart dengan mock lokal dan file sintetis terisolasi:

```bash
python3 scripts/test-pipeline.py --docker-context default
```

Uji integrasi ini membutuhkan Python 3, image Vector lokal, dan Docker Engine native dengan host networking. Ia tidak memakai credentials produksi dan tidak mengirim event ke OpenObserve. Container/direktori uji dibersihkan setelah selesai. [Unit tests Vector](https://vector.dev/docs/reference/configuration/unit-tests/).

## Operasional

```bash
docker compose ps
docker compose logs --since=30m --tail=100 vector
docker compose logs --since=30m --tail=100 openobserve
docker compose stats --no-stream
```

Update manual setelah membaca release notes dan membuat backup state:

```bash
docker compose pull
docker compose up -d
```

Tag image dipin; untuk mengganti versi ubah variabel image secara sengaja, kemudian pull/up. Jangan menghapus `VECTOR_DATA_DIR` untuk memperbaiki query kosong: buffer berisi event yang belum terkirim, sedangkan checkpoint mencegah replay. Buat snapshot storage aktif dengan `python3 scripts/backup-state.py`; helper menghentikan sementara layanan dan memulihkan status sebelumnya. Panduan [backup/update](PANDUAN-PENGGUNAAN.md#11-backup-update-dan-pemulihan) menjelaskan perlindungan state.

## Troubleshooting

### Port 5080 sudah digunakan dan daftar container kosong

Contoh error saat menjalankan `docker compose up`:

```text
ports are not available: exposing port TCP 127.0.0.1:5080
listen tcp4 127.0.0.1:5080: bind: address already in use
```

Port host `5080` sudah digunakan proses lain. Salah satu penyebabnya adalah OpenObserve sudah berjalan pada Docker Engine native (`default`), sementara terminal menjalankan deployment lain pada Docker Desktop (`desktop-linux`). Keduanya dapat berebut port host yang sama meskipun daftar container pada masing-masing engine berbeda.

`docker compose ps` menampilkan **container**, bukan daftar image. Secara default, perintah ini hanya menampilkan container yang berjalan pada context dan project terpilih. Container yang gagal start dapat berstatus **Created** dan baru terlihat dengan `-a`.

#### 1. Temukan deployment dan pemilik port

Dari folder yang berisi `docker-compose.yml`, jalankan:

```bash
docker context show
docker context ls
docker compose ls -a
docker compose ps -a
```

Jika kedua context berikut tersedia, bandingkan status dan published port:

```bash
docker --context default ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
docker --context desktop-linux ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

Contoh hasil yang menjelaskan masalah:

| Engine | OpenObserve | Vector | Port host |
| --- | --- | --- | --- |
| `default` | Up / Running | Up / Running | `127.0.0.1:5080->5080/tcp` |
| `desktop-linux` | Created | Created | Belum berhasil dipublikasikan |

Pada kondisi ini, UI yang dibuka pada `localhost:5080` berasal dari deployment di `default`. Mengulangi startup pada Desktop tetap gagal karena port sudah dipakai deployment yang aktif.

#### 2. Gunakan context deployment yang sudah berjalan

Untuk menjalankan satu perintah pada engine native tanpa mengubah context default CLI:

```bash
docker --context default compose ps
```

Jika ingin memakai perintah `docker compose` biasa pada sesi terminal tersebut:

```bash
export DOCKER_CONTEXT=default
docker compose ps
```

Jika ingin mengganti pilihan context tersimpan untuk terminal berikutnya:

```bash
unset DOCKER_CONTEXT DOCKER_HOST
docker context use default
docker context show
docker compose ps
```

**`docker context use` memengaruhi perintah Docker untuk semua project**, termasuk aplikasi lain. Environment `DOCKER_CONTEXT`/`DOCKER_HOST` atau flag CLI dapat mengubah engine yang dipakai; karena itu contoh di atas membersihkan override terminal sebelum memilih context tersimpan. Memilih context tidak memindahkan storage atau container antar-engine. [Docker contexts](https://docs.docker.com/engine/manage-resources/contexts/).

Jika deployment yang benar sudah berjalan, gunakan deployment itu. Untuk menerapkan perubahan `.env`, lanjutkan ke [pemeriksaan environment dan mount](#perubahan-environment-atau-folder-log-belum-diterapkan) sebelum menjalankan `docker compose up -d` pada context yang benar. Mengubah port saja tidak menyelesaikan masalah salah engine atau salah lokasi data.

#### 3. Jika port tetap bentrok pada engine yang benar

Periksa apakah ada container project lain yang memublikasikan `5080`. Pada Linux, periksa juga listener host:

```bash
sudo ss -ltnp 'sport = :5080'
```

Identifikasi proses/deployment pemilik port sebelum menghentikannya. Jika port memang dipakai aplikasi lain yang tetap dibutuhkan, tentukan port host yang tersedia melalui `OPENOBSERVE_PORT`, lalu sesuaikan alamat browser dan terapkan Compose. Jangan menghapus container atau storage deployment lama hanya untuk menghilangkan konflik port.

### Perubahan environment atau folder log belum diterapkan

**Mengubah `.env` tidak memerlukan rebuild image.** Compose harus membuat ulang container pada engine dan project yang benar. `docker compose restart` serta tombol Start hanya menjalankan ulang container dengan konfigurasi sebelumnya. [Perilaku `docker compose up`](https://docs.docker.com/reference/cli/docker/compose/up/).

#### 1. Pastikan Docker context dan project yang dituju

Jalankan dari folder deployment, misalnya `/srv/OpenObserve`; sesuaikan path ini dengan lokasi instalasi:

```bash
cd /srv/OpenObserve
docker context show
docker context ls
docker compose ls -a
docker compose ps -a
```

Contoh penyebab: `default` mempunyai container **Running** dengan mount lama, sedangkan `desktop-linux` hanya mempunyai container **Created** dengan mount baru. Perubahan `.env` sudah dibaca, tetapi diterapkan ke engine yang berbeda dari aplikasi yang dibuka di browser. Status **Created** belum berarti aplikasi berjalan.

Jika kedua context tersedia, bandingkan daftar container tanpa mencetak environment:

```bash
docker --context default ps -a --filter label=com.docker.compose.project=openobserve --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
docker --context desktop-linux ps -a --filter label=com.docker.compose.project=openobserve --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

Ganti filter `openobserve` jika `COMPOSE_PROJECT_NAME` berbeda. Pilih engine tempat deployment yang benar sudah berjalan. Contoh untuk Docker Engine native:

```bash
export DOCKER_CONTEXT=default
docker compose ps -a
```

Untuk deployment Docker Desktop, pilih context Desktop yang sesuai. `export` berlaku untuk sesi terminal tersebut; pada terminal baru, periksa ulang. Nilai `DOCKER_CONTEXT` yang hanya ditulis di `.env` Compose tidak memilih engine Docker CLI. Jangan menghapus container atau storage pada engine lain sebelum memastikan mana deployment yang dibutuhkan. [Docker contexts](https://docs.docker.com/engine/manage-resources/contexts/).

#### 2. Periksa konfigurasi efektif dan mount container

Validasi `.env` dan Compose, lalu tampilkan **hanya** path sumber log yang dirender:

```bash
docker compose --env-file .env config --quiet
docker compose --env-file .env config --format json | python3 -c 'import json, sys; c = json.load(sys.stdin); print(next(v["source"] for v in c["services"]["vector"]["volumes"] if v["target"] == "/var/log/winston"))'
```

Environment terminal dapat menimpa nilai `.env`. Jika path hasil render masih berbeda dari yang diharapkan, periksa variabel non-rahasia berikut:

```bash
printenv DOCKER_CONTEXT DOCKER_HOST LOG_DIR LOG_SERVICE
```

Variabel yang belum diatur tidak menghasilkan baris. Jika `LOG_DIR` atau `LOG_SERVICE` pada terminal tidak lagi diperlukan, jalankan `unset LOG_DIR LOG_SERVICE`, lalu render ulang. Periksa juga apakah perintah sebelumnya memakai `--env-file`, `-f`, atau nama project yang berbeda. [Prioritas variabel untuk interpolasi Compose](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/).

Bandingkan hasil render dengan bind mount **container Vector yang sedang berjalan**:

```bash
vector_id=$(docker compose ps -q vector)
if [ -n "$vector_id" ]; then
  docker inspect "$vector_id" --format '{{range .Mounts}}{{if eq .Destination "/var/log/winston"}}{{.Source}} -> {{.Destination}}{{end}}{{end}}'
else
  echo 'Vector belum berjalan pada context/project ini; periksa docker compose ps -a.'
fi
```

Jika path hasil render sudah baru tetapi mount masih lama, container belum dibuat ulang pada deployment tersebut. Path `LOG_DIR` harus berupa folder yang sudah ada dan dapat diakses engine Docker. Pada Docker Desktop, periksa File Sharing jika muncul `mounts denied`. Jangan membagikan keluaran `docker compose config` atau `docker inspect` tanpa filter karena dapat memuat credentials.

#### 3. Terapkan perubahan dan verifikasi

Jika yang diubah juga mencakup kredensial root, selesaikan [pemeriksaan/reset akun root](#email-atau-password-root-masih-menggunakan-nilai-lama) terlebih dahulu. Recreate container tidak mengubah akun yang sudah tersimpan.

Untuk perubahan konfigurasi deployment:

```bash
docker compose --env-file .env up -d
docker compose ps
```

Jika container Vector masih memakai mount lama, paksa recreate setelah memastikan context, project, dan file environment sudah benar:

```bash
docker compose --env-file .env up -d --force-recreate vector
```

Ulangi pemeriksaan mount, kemudian periksa nama file yang terlihat dan log internal Vector:

```bash
docker compose exec vector sh -c 'ls -lh /var/log/winston/*.log /var/log/winston/*.log.[0-9]* 2>/dev/null'
docker compose logs --since=10m --tail=100 vector
```

Status `Up` dan healthcheck yang sukses belum membuktikan ingestion berhasil. Jika ada `401`, periksa kredensial ingestion. Jika mount sudah benar tetapi hasil pencarian masih menampilkan aplikasi lama, lanjutkan ke bagian berikut. Recreate dengan path storage yang sama mempertahankan data; jangan menghapus `OPENOBSERVE_DATA_DIR`, `VECTOR_DATA_DIR`, atau checkpoint untuk memaksa perubahan mount.

### Sumber log berubah tetapi label atau hasil pencarian masih lama

`LOG_DIR` memilih folder sumber, sedangkan `LOG_SERVICE` memberi label aplikasi. Mengubah salah satunya tidak otomatis mengubah yang lain. Contoh untuk aplikasi pengganti:

```dotenv
LOG_DIR=/srv/RESTful-API-B/logs
LOG_SERVICE=restful-api-b
LOG_ENVIRONMENT=production
```

Setelah recreate Vector, cari record baru menggunakan filter yang sesuai:

```sql
service = 'restful-api-b' AND environment = 'production'
```

Log aplikasi sebelumnya tetap berada di OpenObserve sampai kebijakan retensi menghapusnya. Mengubah `LOG_DIR` tidak menghapus riwayat atau mengganti label record lama. Antrean disk juga dapat menyelesaikan pengiriman event sumber sebelumnya. Gunakan rentang waktu kejadian, `service`, `environment`, dan `log_file` untuk membedakan sumber.

Jika belum ada record baru, periksa apakah aplikasi benar-benar menulis log, timestamp termasuk dalam rentang pencarian, serta file cocok dengan pola `.log`/`.log.N`. Arsip `.gz` tidak otomatis dibaca oleh konfigurasi ini. Jangan menghapus checkpoint untuk memunculkan data lama karena replay dapat membuat duplikasi.

### Email atau password root masih menggunakan nilai lama

`ZO_ROOT_USER_EMAIL` dan `ZO_ROOT_USER_PASSWORD` dipakai saat inisialisasi akun root. Akun yang sudah tersimpan dalam storage tidak otomatis diganti ketika `.env` berubah. Ini berbeda dari perubahan port, mount, atau label container. [Dokumentasi setup OpenObserve](https://openobserve.ai/docs/getting-started/).

Pada Compose ini, kredensial ingestion Vector memakai `OPENOBSERVE_INGEST_USER`/`OPENOBSERVE_INGEST_PASSWORD`; jika kosong, nilainya mengikuti `ZO_ROOT_USER_*`. Akibatnya, mengubah email root di `.env` sebelum memperbarui akun dapat membuat Vector menerima **401 Unauthorized**, meskipun UI masih dapat dibuka dengan akun lama.

Jika hanya ingin mengembalikan ingestion, gunakan credentials akun yang masih valid pada konfigurasi ingestion atau kembalikan nilai root yang sesuai, lalu jalankan `docker compose up -d`. Jika memang ingin mereset root menggunakan kedua nilai baru dari `.env`, gunakan prosedur berikut pada context deployment yang benar:

1. Isi email dan password root yang diinginkan pada `.env`. Pastikan password memenuhi kebijakan versi yang terpasang.
2. Buat snapshot storage aktif dan konfigurasi:

   ```bash
   python3 scripts/backup-state.py
   ```

3. **Setelah backup berhasil**, hentikan layanan dan jalankan reset akun root:

   ```bash
   docker compose stop vector openobserve
   docker compose run --rm --no-deps openobserve reset -c root
   ```

4. Jika reset berhasil, hidupkan layanan:

   ```bash
   docker compose up -d
   docker compose ps
   ```

5. Logout dari UI, login dengan credentials baru, lalu periksa akses organisasi dan ingestion. Jika memakai akun ingestion terpisah, pastikan variabel ingestion tetap sesuai akun tersebut; reset root tidak otomatis memperbarui akun lain.

Jika reset gagal, periksa pesan kegagalan sebelum melanjutkan dan gunakan snapshot sebagai dasar pemulihan yang terencana. Jangan menghapus metadata/storage untuk mengganti email. Perintah `reset -c root` menargetkan akun root; jangan menggantinya dengan reset komponen lain. [CLI reset root](https://openobserve.ai/docs/administration/maintenance/operator-guide/cli-commands/), [penjelasan maintainer tentang reset email/password dari environment](https://github.com/openobserve/openobserve/issues/2751).

### Ringkasan gejala lain

| Gejala | Pemeriksaan / tindakan |
| --- | --- |
| `bind: address already in use` pada `5080`, tetapi `docker compose ps` kosong | Periksa kedua Docker engine dan container Created melalui `ps -a`; ikuti [troubleshooting konflik port](#port-5080-sudah-digunakan-dan-daftar-container-kosong) |
| Compose terlihat kosong padahal UI aktif | Periksa `docker context show` dan `DOCKER_CONTEXT` pada terminal; pilih engine deployment yang benar sebelum menjalankan `docker compose` |
| `.env` atau `LOG_DIR` sudah diubah tetapi mount masih lama | Bandingkan konfigurasi efektif, context/project, dan mount container; ikuti [langkah perubahan environment](#perubahan-environment-atau-folder-log-belum-diterapkan) |
| Email root tetap lama atau Vector menjadi `401` setelah email diubah | Akun tersimpan tidak otomatis berubah; ikuti [pemeriksaan/reset root](#email-atau-password-root-masih-menggunakan-nilai-lama) |
| Sumber baru masih diberi label aplikasi lama | Sesuaikan `LOG_SERVICE`, recreate Vector, dan bedakan record baru dari riwayat; lihat [label dan hasil pencarian](#sumber-log-berubah-tetapi-label-atau-hasil-pencarian-masih-lama) |
| Mount file menjadi direktori / `not a directory` | Pastikan `vector.toml` benar-benar file. Gunakan Compose dari folder ini; konfigurasi baru menolak pembuatan source bind yang tidak ada |
| `mounts denied` pada Desktop | Settings → Resources → File Sharing, izinkan path sumber log, konfigurasi, dan storage; untuk deployment native gunakan `export DOCKER_CONTEXT=default` |
| Password root ditolak saat startup | Periksa kebijakan password versi terpasang; contoh password kosong wajib diganti |
| Vector mencari `vector.yaml` | Service kini memberi `--config /etc/vector/vector.toml` secara eksplisit |
| Basic auth 401 | Periksa credentials ingestion yang efektif serta izin organisasi. Dua nilai ingestion yang diisi harus berasal dari akun yang sama |
| HTTP 400 saat ingestion `_json` | Gunakan encoding JSON dengan framing array bawaan HTTP sink; jangan menambahkan `framing.method = "newline_delimited"`. Healthcheck yang sukses belum membuktikan batch diterima |
| Timestamp bergeser | Periksa timestamp sumber, `LOG_TIMEZONE`, dan timezone tampilan; cari `timestamp_parse_error = true` |
| JSON malformed | Cari `parse_error = true`; `raw_log` menyimpan baris aslinya. Ini bukan error aplikasi baru |
| Log berhenti saat OpenObserve bermasalah | Periksa sink retry, disk buffer, kapasitas disk, dan umur file sumber; antrean penuh memberi backpressure |
| Error besar tidak masuk | Periksa log Vector dan batas `VECTOR_MAX_LINE_BYTES`; satu baris melebihi batas tidak otomatis dipecah menjadi JSON valid |
| Log rotasi tidak muncul | `.log.N` didukung; `.gz` sengaja tidak otomatis direplay. Tinjau checkpoint/rotasi dan kebutuhan backfill |
| `Too old data` | Periksa batas umur ingestion dan timestamp asli; jangan memalsukan waktu kejadian |
| Home Events 0 | Statistik ringkasan dapat tertunda; verifikasi melalui Logs dengan waktu kejadian yang tepat |
| Field query tidak ditemukan | Periksa schema dan data baru; field canonical tidak ada pada semua record historis |
| Tidak bisa menghapus folder state | Jangan menghapus state untuk troubleshooting. Backup dahulu; reset adalah operasi kehilangan data |

OpenObserve image minimal tidak menyediakan shell/curl untuk healthcheck berbasis exec biasa. `depends_on` hanya mengatur urutan start; retry/buffer Vector menangani endpoint yang belum siap. Cek HTTP readiness dari luar container dan verifikasi ingestion, bukan hanya status `Up`.

[Panduan troubleshooting lengkap](PANDUAN-PENGGUNAAN.md#12-troubleshooting-pencarian-dan-pipeline).

## Files

- [docker-compose.yml](docker-compose.yml): service, bind mount, pengaturan env, dan rotasi log Docker.
- [.env.example](.env.example): template instalasi baru; `.env` aktual diabaikan Git.
- [vector.toml](vector.toml): pembacaan file, normalisasi, dan sink dengan disk buffer/acknowledgements.
- [vector-tests.toml](vector-tests.toml): fixture transform sintetis.
- [scripts/test-pipeline.py](scripts/test-pipeline.py): uji integrasi mock yang terisolasi.
- [scripts/backup-state.py](scripts/backup-state.py): snapshot storage aktif dan konfigurasi dengan akses terbatas.
- [PANDUAN-PENGGUNAAN.md](PANDUAN-PENGGUNAAN.md), [CONTOH-QUERY.md](CONTOH-QUERY.md): penggunaan dan pencarian.

Rujukan teknis: [integrasi Vector–OpenObserve](https://openobserve.ai/docs/ingestion/logs/vector/), [Vector File source](https://vector.dev/docs/reference/configuration/sources/file/), [HTTP sink/buffer](https://vector.dev/docs/reference/configuration/sinks/http/), [VRL remap](https://vector.dev/docs/reference/configuration/transforms/remap/), [OpenObserve SQL](https://openobserve.ai/docs/reference/sql-reference/).
