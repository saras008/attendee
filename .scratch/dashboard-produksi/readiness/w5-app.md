# Gelombang 5 · API dan web pada dua server

Status implementasi lokal. Validasi dua host fisik, jaringan, penyimpanan nyata dan pemulihan masih diperlukan.

## Kontrak proses

Kedua API memakai commit penuh yang sama di `CLUSTER_RELEASE`. Peran `CLUSTER_NODE=primary` menjalankan tugas periodik bawaan satu kali dalam satu proses Uvicorn. Jalankan satu replika API per host. Pekerja antrean terpisah hanya di primary. Peran `secondary` hanya melayani API dan memakai PostgreSQL utama lewat TLS, termasuk koneksi terpisah untuk konfirmasi penerimaan. Sertifikat utama harus memuat alamat IP utama di SAN. Kedua server harus sinkron waktunya.

Kedua web memakai satu origin HTTPS publik dan cookie Secure. Gunakan kunci JWT, BFF, enkripsi penyimpanan, konfigurasi bukti, kebijakan retensi selfie, slot penerimaan dan konfigurasi S3 yang sama. Profil S3 aktif di database tetap didahulukan. Profil lokal dan endpoint HTTP ditolak. Pindahkan bukti lama beserta referensinya dan validasi akses lintas host sebelum cutover. Tidak ada migrasi objek otomatis. Aktifkan fitur ekspor foto hanya dengan kunci dan URL verifikasi yang sesuai.

## Pemeriksaan balancer

Periksa `GET /api/health/lb` di port web masing-masing host dengan batas waktu minimal 5 detik. Hanya HTTP 200 boleh menerima trafik. Web memeriksa `/health/lb` pada API lokal tanpa meneruskan cookie. Probe memeriksa database, replay standby, Redis, profil penyimpanan aktif dan pembatasan pemulihan. Probe tidak melakukan unggahan S3. Validasi unggah, baca, hapus data sintetis dan akses lintas host secara terpisah. Batasi akses probe di balancer. Pertahankan Host dan skema HTTPS publik.

Status pemeliharaan berasal dari primary. API menerbitkannya ke Redis setiap dua detik dengan autentikasi HMAC yang terikat konfigurasi. Secondary menolak permintaan bisnis dan probe balancer saat status hilang, berbeda, kedaluwarsa setelah 10 detik atau Redis gagal. Gangguan API primary yang berkepanjangan ikut menghentikan secondary. Redistribusi trafik saja tidak menyediakan failover data. Mode baca saja dan esensial tetap melayani rute yang diizinkan. Sebelum restore, hentikan penerimaan trafik di kedua host, tunggu permintaan berjalan selesai, dan ikuti prosedur pemulihan. Jangan mengandalkan propagasi status instan.

Arahkan administrasi arsip database dan laporan tata kelola ke primary karena direktori arsip, histori monitor dan berkas status pekerja berada di sana. Periksa login, refresh, logout, penolakan sesi yang dicabut, unggahan dan unduhan bergantian antarserver. Simulasikan status kedaluwarsa serta putusnya replika di lingkungan uji sebelum membuka trafik nyata.

## Bukti lokal

Uji terisolasi pada `tests/test_cluster_application.py`, `tests/test_production_process.py`, dan dua pemeriksaan tanpa database dari `tests/test_health.py` lulus. Dua uji Vitest `frontend/src/app/api/health/lb/route.test.ts` serta lint terarah lulus. Pengujian ini memakai data sintetis. Uji replay nyata memerlukan database terisolasi dan standby.
