# Evaluasi penutupan Fase 1

**Tetap terbuka.** Pekerjaan Fase 2 yang prasyarat lokalnya terpenuhi dapat dimulai dengan data sintetis. Pilot dan produksi belum disahkan. Evaluasi Codex atas salinan kerja 0bab090 dengan perubahan lokal hingga migrasi 0097, 31 Desember 2026. Status mengacu pada [pelacak](../implementation-progress.md) dan [roadmap](../roadmap.md). Bukti lama belum diuji ulang sebagai satu calon rilis.

Dari 14 tiket, 11 memenuhi daftar periksa lokal. Tiga P0 masih memiliki kotak terbuka. Dari 11 tadi, tiket 11 dan 12 tetap bergantung pada persetujuan 10 untuk aktivasi. Validasi 14 khusus untuk biometrik. Jangan menahan jalur nonbiometrik hanya karena validasi wajah belum tersedia.

| Bukti | Kesimpulan dan pekerjaan tersisa | Penanggung jawab yang diusulkan |
|---|---|---|
| [02](akses.md), [04](rls.md), [05](gelombang-rls.md) | Uji isolasi lokal tersedia. Ulangi dengan peran aplikasi, worker dan pembaca laporan di staging. Rekonsiliasi tabel baru termasuk privacy_cases yang dibatasi API tanpa RLS. | Backend dan DBA |
| [06](sesi.md), [07](pusat-keamanan.md), [08](persetujuan.md), [09](audit-sensitif.md) | Bukti sesi, pemisahan persetujuan dan audit tersedia. Verifikasi origin passkey, dua pemeriksa berbeda, penolakan akses dan jejak audit di lingkungan bersama. | Keamanan dan QA |
| [10](retensi.md), [11](pembersihan.md), [12](permintaan-privasi.md) | Draf 19 kategori belum disahkan. Catat keputusan per kelas, petugas, dasar dan masa simpan. Uji pemulihan database dan objek lengkap beserta penahanan serta pencabutan terbaru sebelum membuka hasil restore. | HR, privasi, hukum dan operasi |
| [13](perangkat-pilot.md), [14](biometrik.md) | Simulasi perangkat dan jalur alternatif tersedia. Uji perangkat fisik dan prosedur gangguan. Untuk aktivasi wajah minta laporan akurasi, deteksi penyajian palsu, persetujuan privasi dan UAT. Biometrik tetap mati. | Operasi lapangan dan keamanan |
| [88](lingkungan.md), [100](../issues/100-hard.md) | Isolasi dan gangguan lokal teruji. Lengkapi bukti staging dan periksa paket rilis di bawah. | Infrastruktur dan penanggung jawab rilis |

## Tiket 100 · Pemeriksaan calon rilis

**Sebagian terverifikasi.** 45 kasus lulus pada PostGIS sementara dengan dua peringatan deprekasi. [Konfigurasi](../../../tests/test_config.py) menolak placeholder yang diuji. [Akses objek](../../../tests/test_retention_policy.py) menolak bukti lintas organisasi dan kedaluwarsa sebelum penyimpanan dibaca. [Unggahan](../../../tests/test_sync_media_service.py) menguji tipe metadata salah. [Kesehatan](../../../tests/test_health.py) menguji kesiapan gagal, pemulihan dan penyamaran detail. Pengulangan dari root proyek memakai basis data baru.

```sh
scripts/test-isolated.sh tests/test_config.py tests/test_health.py tests/test_security.py tests/test_error_hygiene.py tests/test_storage_profiles_api.py tests/test_sync_media_service.py tests/test_retention_policy.py tests/test_phase6_api.py::test_phase6_dashboard_permissions_reports_and_evidence
```

Pemeriksaan terpisah menggunakan Redis tiruan pada [pembatas laju](../../../app/core/rate_limit.py) dengan batas dua panggilan per 60 detik dan fail_closed aktif. Dua panggilan diterima, ketiga menghasilkan 429, gangguan menghasilkan 503 lalu panggilan pulih. [Login dan refresh](../../../app/api/v1/auth.py) menggunakan mode ini. Uji ini belum membuktikan konfigurasi Redis terpasang.

[Pemeriksaan Caddy](../../../docker/caddy/Caddyfile) menemukan HSTS, nosniff, DENY, kebijakan perujuk dan izin. [Compose produksi](../../../docker-compose.prod.yml) menetapkan cookie aman dan menghapus pemetaan port layanan internal. APP_URL wajib diisi, sehingga skema HTTPS aktual tetap harus diperiksa.

### Bukti yang harus dilampirkan sebelum menutup 100

- [ ] Ikuti [panduan deployment](../../../docs/PRODUCTION_DEPLOYMENT.md) pada staging terisolasi. Catat identitas build, pengalihan HTTP, sertifikat, header aktual, cookie dan hasil akses anonim serta lintas organisasi ke objek sintetis. Uji ukuran, isi dan jenis berkas yang tidak cocok.
- [ ] Jalankan [pemindaian dependensi](../../../scripts/scan_dependencies.sh) dalam CI yang diizinkan. Lampirkan ringkasan temuan dan penyelesaiannya. pip-audit tidak tersedia di lingkungan ini. Tidak ada laporan pemindaian baru. Flutter analyze hanya analisis statis.
- [ ] Ulangi gangguan database dan Redis di staging. Verifikasi kesiapan 503, liveness 200, peringatan diterima piket, pemulihan 200, serta kontinuitas absensi dan SOS. Catat waktu dan hasil tanpa rahasia. Gangguan lokal tiket 88 belum membuktikan kanal piket.

Jika hasil menyimpang, hentikan promosi dan gunakan versi teruji dengan skema kompatibel. Cocokkan ulang [checklist produksi](../production-checklist.md) dan [persiapan Fase 2](../fase-2/persiapan.md) setelah bukti lengkap.
