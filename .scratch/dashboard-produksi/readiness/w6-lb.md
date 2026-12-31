# Gelombang 6 · Pengalihan trafik dashboard

Gunakan [contoh HAProxy](../../../docker/haproxy/cluster.cfg) untuk satu origin publik HTTPS pada port 443. Jika perangkat penyeimbang sudah tersedia, terapkan aturan yang sama di sana. Layanan ini berada di luar kedua proyek Compose. Pastikan jalur penyeimbang sendiri memiliki redundansi.

## Konfigurasi operator

1. Pada penyeimbang, tetapkan `PUBLIC_HOST` ke nama DNS publik tanpa skema, path atau port, sesuai `APP_URL`. Samakan `PRIMARY_BIND_IP` dan `REPLICA_BIND_IP` dengan kedua mesin Compose. Setelah promosi, perbarui pemetaan IP dan pastikan primary yang baru menerima tugas operasional.
2. Pasang sertifikat TLS publik beserta rantai dan private key sebagai satu PEM read-only di `/run/secrets/dashboard.pem`. Batasi pembacaan ke proses penyeimbang. Contoh HAProxy 3.2 menerima TLS pada port 8443 internal yang dipetakan dari port publik 443. Alihkan HTTP ke HTTPS pada lapisan publik atau tutup port 80. Uji konfigurasi dengan `haproxy -c -f /usr/local/etc/haproxy/haproxy.cfg` dalam lingkungan penyeimbang yang sudah menerima sertifikat dan ketiga variabel.
3. Hubungkan IP privat kedua server di port 3000 hanya melalui jaringan terlindung dan terenkripsi. Batasi firewall ke alamat penyeimbang. Jangan teruskan alamat klien dari header yang dikirim pengguna. Contoh menggunakan alamat koneksi masuk langsung. Pastikan penyeimbang merupakan titik masuk publik apabila pembatasan bergantung pada alamat sumber.
4. Periksa `GET /api/health/lb` secara langsung ke setiap web setiap 5 detik, timeout pemeriksaan 5 detik, timeout koneksi 3 detik. Hanya status 200 yang sehat. Awali dengan semua target di luar rotasi, tunggu dua keberhasilan berurutan sebelum masuk dan dua kegagalan sebelum keluar. Selama deteksi masih ada permintaan yang dapat gagal. Contoh menonaktifkan upaya ulang otomatis agar operasi tulis tidak terkirim ulang.
5. Gunakan round-robin untuk dashboard umum. Arahkan `/api/backend/admin/database-backups`, `/api/backend/admin/system-health` dan `/api/backend/reports/governance` beserta subpath hanya ke primary karena bergantung pada berkas lokal. Bila primary tidak sehat, kembalikan 503 untuk ketiganya. API secondary juga menolak operasi ini jika salah rute. Jalur probe web dan API seluler tidak dipublikasikan pada contoh ini.
6. Sebelum pemeliharaan, hentikan penerimaan trafik ke node sasaran dan tunggu permintaan berjalan selesai. Saat failover data, keluarkan kedua node terlebih dahulu. Tunggu proses fencing, pemulihan dan verifikasi data sebelum mengaktifkan kembali rotasi. Jangan mengandalkan deteksi penyeimbang untuk mencegah dua primary.

## Simulasi terisolasi

Jalankan `scripts/test-cluster-lb.sh` dari checkout menggunakan Docker lokal dan OpenSSL. Skrip membuat jaringan internal sementara tanpa port host, sertifikat sementara, HAProxy 3.2, dua web Node 22 dan klien HTTPS. Kedua web memuat handler probe TypeScript aplikasi dengan import konfigurasi lokal. API HTTP simulasi mengembalikan status siap atau tidak tersedia. Respons bisnis sintetis menandai mesin yang dipilih.

Latihan memeriksa pembagian trafik, aturan header dan Host, penolakan akses probe publik, rute lokal primary, degradasi satu API, kondisi seluruh target tidak sehat, pemulihan bertahap, dan putusnya web primary. Uji ini mengukur keberhasilan perpindahan setelah penyeimbang mendeteksi kondisi. Ia tidak mengukur SLA, memigrasikan sesi nyata atau menjalankan seluruh aplikasi Next.js dan FastAPI.

Dalam deployment nyata, hilangnya heartbeat API primary selama 10 detik atau kegagalan replay PostgreSQL dapat menghentikan kedua node. Pengalihan ke secondary saat web primary mati hanya berlaku selama dependensi dan heartbeat tetap sehat. Uji terpisah `tests/test_cluster_application.py` memeriksa handler FastAPI dengan dependensi sintetis. Uji browser lintas host, MFA, pencabutan sesi, S3 dan pemulihan data wajib di staging sebelum pembukaan trafik.

## Hasil lokal

Simulasi HTTPS lulus dalam enam kondisi berturut-turut. Kedua target aktif, primary saja, seluruh target 503, secondary saja, kedua target pulih dan secondary saja setelah container web primary dihentikan. Sepuluh uji backend cluster, tiga uji Vitest untuk CSRF dan probe, Ruff, ESLint terarah dan pemeriksaan tipe frontend lulus. Belum ada pengukuran pada jaringan dua mesin produksi.
