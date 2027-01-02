# Staging mobile Android — tiket 25

Gunakan data sintetis. Stack ini hanya mencakup API mobile dan dependensinya. [Staging dashboard](dashboard-staging.md) memiliki proyek sendiri. Jangan menggabungkan berkas Compose atau menyalin .env dari lingkungan lain.

| Lingkungan | Identitas Android | API dan penyimpanan |
|---|---|---|
| Development | com.smartattendance.employee.dev, label DEV | Emulator 10.0.2.2 atau USB 127.0.0.1 port 8000. Gunakan data, Redis, foto dan akun lokal khusus pengembangan. |
| Staging | com.smartattendance.employee.staging, label STAGING | API lokal melalui 127.0.0.1 port 18080. PostGIS attendance_staging, Redis dan foto memakai tiga volume proyek smart-attendance-staging. |
| Production | com.smartattendance.employee, label asli | HTTPS dan kunci rilis produksi. Infrastruktur, database, Redis serta penyimpanan bukti privat mengikuti [runbook produksi](PRODUCTION_DEPLOYMENT.md). |

Firebase tidak aktif pada snapshot ini. Untuk tiket 11 dan 22, sediakan tiga proyek terpisah dengan ID paket yang sesuai. Jangan memakai token layanan atau google-services.json produksi pada staging. Akses S3, pengiriman eksternal dan biometrik produksi tidak diperlukan untuk pengujian ini. Staging menggunakan volume foto lokal. Jika penyimpanan objek diaktifkan kemudian, gunakan bucket dan hak akses terpisah.

## Menyiapkan staging lokal

Jalankan dari root repo pada Docker lokal. Hanya perintah init pertama yang membuat kredensial sintetis privat di luar repo. Jika berkas sudah ada, lewati init. Kredensial dibuat dengan izin 0600 di ${XDG_CONFIG_HOME:-$HOME/.config}/smart-attendance/staging.env. Jangan bagikan berkas itu. Jangan gunakan perintah config tanpa --quiet pada stack aktif.

```bash
.venv/bin/python scripts/check-mobile-staging.py --startup
scripts/staging.sh init
scripts/staging.sh check
scripts/staging.sh up
scripts/staging.sh verify
scripts/staging.sh status
curl -fsS http://127.0.0.1:18080/health/ready
```

Periksa model Compose dengan nilai sintetis sebelum memulai. Verifikasi runtime memeriksa binding database dan cache, penyimpanan foto lokal, ketiadaan variabel layanan eksternal dan kesiapan API. Perintah up menjalankan migrasi dan bootstrap khusus database staging. Jaringan private bersifat internal. Hanya proxy yang memiliki jalur ingress, dengan port terikat pada loopback. Akun awal untuk database baru adalah `admin@mobile-staging.example.org`. Alamat admin lama dengan akhiran `.test` ditolak skema login. Bootstrap tidak menulis ulang akun yang sudah ada. Gunakan prosedur pemulihan yang sah atau proyek sintetis terpisah tanpa menghapus data lama. Akun ini tidak menggantikan akun karyawan untuk login Android. Tumpukan ini tidak menyediakan dataset karyawan pilot. Gunakan akun uji yang dibuat di staging. Jangan membuat penanda fixture di database ini.

## HP uji

Aktifkan debugging USB, gunakan satu perangkat uji dan izinkan koneksi ADB. Untuk APK staging debug yang sudah terpasang, gunakan adb reverse tcp:18080 tcp:18080. Untuk menjalankan dari sumber setelah memasang dependensi Flutter, gunakan perintah berikut.

```bash
cd mobile
./scripts/run_staging.sh
```

Pengecualian HTTP staging hanya untuk endpoint debug http://127.0.0.1:18080/api/v1 melalui USB. Jangan membuka port tersebut ke LAN. Untuk staging jarak jauh gunakan HTTPS, misalnya https://api.staging.example.test/api/v1 dengan domain yang benar-benar diprovisikan. Penanda staging atau stg harus dipisahkan titik atau tanda hubung. Periksa DNS dan isolasi layanan remote sebelum menggunakannya. Validasi nama host tidak membuktikan identitas infrastruktur eksternal.

Kembali ke root repo untuk menghentikan layanan memakai scripts/staging.sh stop. Volume tetap tersedia. Hapus pemetaan USB pada HP uji memakai adb reverse --remove tcp:18080. Jangan menghapus data aplikasi bila ada bukti belum terkirim.

## Reproduksi dan batas rilis

Ikuti [README Android](../mobile/README.md) untuk mengekspor masukan build ke direktori kosong. Hasil ekspor memuat manifest SHA256, kode plugin instalasi, aset, berkas Gradle, lockfile dan tes. SDK Flutter menyediakan wrapper pada salinan bersih. Jika cache siap gunakan flutter pub get --offline --enforce-lockfile. Reproduksi di sini memverifikasi input, identitas, label dan aktivitas, tanpa menjanjikan byte APK identik antarhost.

CI membaca gitlink mobile dari repo induk. Untuk repo privat gunakan akses baca terbatas melalui MOBILE_READ_TOKEN bila token standar tidak mencukupi. Sebelum rilis, tinjau dan catat perubahan di repo mobile termasuk packages/installation serta aset, terbitkan revisi yang disetujui, lalu perbarui gitlink induk. Jangan mengganti working tree aktif dengan checkout lama. Selama gitlink belum diperbarui, gunakan snapshot dengan manifest untuk mereproduksi perubahan lokal. Jangan gunakan hasil debug untuk distribusi produksi.

Pemeriksaan identitas di backend mengikuti APP_ENV server, terpisah dari pilihan klien. Mode pemeriksaan APK dan pengikatan perangkat mempertahankan kebijakan sebelumnya. Login dengan bukti perangkat tidak diaktifkan otomatis. Kunci staging dan produksi harus terpisah. Untuk rollback, hentikan staging, pulihkan versi server dan APK yang kompatibel untuk lingkungan yang sama dan periksa antrean sebelum beralih.

## Migrasi perangkat per kelompok

Gunakan lingkungan staging tersendiri yang telah disetujui, dengan akun sintetis dan kantor utama yang eksplisit. Compose lokal standar tiket 25 tetap mematikan biometrik dan tidak memuat model wajah. APK migrasi saja tidak dapat mengaktifkan registrasi di sana. Untuk pengujian otomatis tanpa perangkat gunakan [rangkaian terisolasi tiket 02](../.scratch/mobile-produksi/verification-02.md). Jangan menambahkan kredensial produksi ke staging.

### Persiapan server

1. Pastikan migrasi skema terpasang, jam server benar, kunci enkripsi biometrik khusus staging tersedia, model wajah telah diverifikasi dan pemrosesan wajah aktif. Sediakan akun uji dengan tepat satu personel aktif, satu kantor utama dan templat disetujui. Verifikasi kanal pemberitahuan uji dan akses HR terpisah dengan MFA. Gunakan penerima sintetis yang dikendalikan tim uji.
2. Catat persetujuan, UUID organisasi, UUID kantor, waktu mulai, build, versi server dan penanggung jawab pemulihan. Gunakan nilai contoh di bawah hanya sebagai pola untuk konfigurasi proses FastAPI staging. Dua UUID tersebut fiktif. Pengaturan kelompok tidak berlaku di produksi.
3. Siapkan login bertanda tangan di server terlebih dahulu. Uji penerimaan kredensial lama, penolakan kelompok di luar lingkup dan pemisahan sesi web sebelum mengaktifkan pendaftaran dan penggantian untuk lokasi yang disetujui. Jadwal dihitung dari waktu mulai yang dikonfigurasi, termasuk saat pendaftaran dihentikan sementara.

```dotenv
APP_ENV=staging
DEVICE_PROOFS_ENABLED=true
DEVICE_REGISTRATION_ENABLED=true
DEVICE_REPLACEMENT_ENABLED=true
DEVICE_MIGRATION_COHORTS='{"11111111-1111-4111-8111-111111111111":{"22222222-2222-4222-8222-222222222222":"2030-01-01T00:00:00+07:00"}}'
```

Setiap organisasi memetakan kantor utama ke waktu mulai berzona. Staging tanpa jadwal menolak registrasi dan aktivasi pengganti. Keanggotaan berasal dari basis data pada kedua langkah tantangan. Pendaftaran dan penggantian memerlukan organisasi serta kantor utama aktif yang tidak dihapus. Jika salah satunya dinonaktifkan di antara kedua langkah, server menolak penyelesaian tanpa memperpanjang masa transisi. Jadwal berlaku selama 14 × 24 jam untuk login lama. Setelah itu, akun yang belum bermigrasi wajib menggunakan registrasi bertanda tangan. Akun yang sudah bermigrasi langsung kehilangan akses UUID. Login bertanda tangan untuk instalasi yang sudah aktif tetap tersedia setelah jadwal dihapus. Perubahan kantor utama atau penghapusan jadwal dapat mengubah tenggat akun yang belum bermigrasi. Tinjau mutasi tersebut sebelum perubahan.

### Pasangan klien dan server

| Klien | Konfigurasi Android | Penggunaan |
|---|---|---|
| Lama | Kedua opsi false | Uji kompatibilitas sebelum migrasi |
| Bertanda tangan | DEVICE_PROOFS_ENABLED=true | Login, refresh dan pendaftaran bila disetujui server |
| Migrasi | Kedua opsi true | Skenario kehilangan, status, transfer, pemulihan dan aktivasi pengganti |

Dari direktori mobile, gunakan alamat staging HTTPS yang telah diverifikasi. Contoh berikut menggunakan domain sintetis.

```bash
STAGING_API_BASE_URL=https://api.staging.example.test/api/v1 \
DEVICE_PROOFS_ENABLED=true DEVICE_REPLACEMENT_ENABLED=true ./scripts/run_staging.sh
```

Jika migrasi gagal, hentikan distribusi dan nonaktifkan DEVICE_REGISTRATION_ENABLED serta DEVICE_REPLACEMENT_ENABLED pada server. Pertahankan DEVICE_PROOFS_ENABLED, jadwal, status pencabutan dan antrean. Uji login terikat, penolakan UUID, penangguhan dari perangkat aktif atau HR, dan pemulihan manual bukti. Jangan memasang klien UUID sebagai pemulihan akun terverifikasi. Gunakan prosedur kehadiran darurat dengan tinjauan independen bila diperlukan.
