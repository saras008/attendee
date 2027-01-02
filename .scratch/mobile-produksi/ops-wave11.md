# Gelombang 11 · Pemeriksaan operasional sebelum pilot dan perluasan

**Keputusan lokal tetap hold.** Pemeriksa menguji konsistensi dokumen secara offline. Infrastruktur harus memeriksa sumber resmi, identitas peninjau, waktu pengukuran dan kecocokan lingkungan. Berkas JSON yang disusun sendiri tidak membuktikan keadaan server atau otorisasi.

| Tiket | Implementasi lokal | Verifikasi eksternal tersisa |
|---|---|---|
| [26](verification-26.md) | Umur cadangan penuh dan perubahan, enkripsi, salinan bukti di luar host, retensi, alarm, angka RPO/RTO dan rekonsiliasi | Ukur pemulihan PITR dari salinan eksternal ke host berbeda, termasuk bukti. Simulasi satu host tetap sementara. |
| [37](verification-37.md) | Versi API lama berbeda, build lama lebih kecil dan sesuai manifest bila tersedia, kompatibilitas kedua klien, antrean pulih utuh pada skema baru | Jalankan latihan pada versi lama yang didukung dan kandidat nyata. Cocokkan identitas transaksi satu per satu dan lampirkan audit. |
| [34](verification-34.md) | Pasangan APK/AAB, pin, endpoint, bukti perangkat aktif, revisi CI, UAT dan bukti operasi terikat pada persetujuan | Verifikasi DNS, TLS, firewall, cookie, isolasi port, sinkronisasi waktu, rahasia, pemantauan, kesiapan layanan, 2FA admin saat pemasangan awal, bukti lapangan dan tujuh keputusan nyata. |
| [35](verification-35.md) | Tujuh persetujuan terikat pada seluruh isi permintaan selain persetujuan itu sendiri | Pilot 14 hari, hasil kapasitas setara produksi, hubungan artefak, pengamatan dan keputusan baru pada setiap tahap. |

## Menyiapkan berkas operasi untuk 34

Ikuti perintah [34](verification-34.md) di checkout bersih dengan submodul sesuai HEAD. Simpan berkas kerja di luar checkout. Ambil receipt asli CI dari main dengan enam pekerjaan sukses serta URL lengkap staging HTTPS sampai /api/v1 dari sumber terpisah. Pemeriksa mencocokkan hash URL persis, termasuk garis miring akhir. Jangan masukkan PIN pengguna, token, foto atau kontak pribadi.

Isi templat init-operations dengan kandidat staging dari hash APK, UUID organisasi dan dua revisi Git 40 karakter. Gunakan waktu ISO 8601 berzona, bilangan bulat dalam detik yang dibulatkan ke atas, serta boolean JSON. Setiap bagian memerlukan rujukan evidence yang sama dengan register.

- `deployment` mengacu ke `deployment`. Semua kontrol harus telah diuji dan bernilai true.
- `backup` mengacu ke `26_off_host_backups`. Ambil penanda waktu terbaru dari pemantauan yang telah ditinjau. Umur maksimum 24 jam untuk salinan penuh dan 15 menit untuk perubahan. Kedua waktu diperiksa setiap kali tanpa mengganti cakupan persetujuan saat pemantauan diperbarui. Perubahan sumber bukti atau kontrol membutuhkan persetujuan ulang.
- `restore` mengacu ke `26_restore`. Batas lokal untuk latihan bulanan adalah 31 hari. RPO maksimal 900 detik dan RTO 1–7200 detik. Minimal satu bukti, nol hilang, nol ganda, rekonsiliasi berhasil. Persetujuan harus sesudah atau bersamaan dengan latihan.
- `rollback` mengacu ke `37_rollback`. Minimal satu transaksi tertunda, semua dipulihkan tanpa kehilangan atau duplikasi. Catat revisi sebelumnya, build lama dan hasil uji skema serta kedua klien.

Pada 35, jalankan pemeriksa dengan `approvals` kosong untuk mendapatkan sidik cakupan. Perubahan tahap, target, bukti rollback, hasil kapasitas atau data pilot membatalkan persetujuan lama. Hasil tertinggi tetap review_only. Tidak ada aktivasi otomatis.

## Verifikasi lokal

```sh
.venv/bin/python -m unittest tests.test_pilot_readiness tests.test_pilot_rollout tests.test_pilot_handoff tests.test_pilot_metrics tests.test_mobile_uat tests.test_release_review scripts.test_mobile_kit
```

Uji menggunakan data sintetis dan pengganti pemeriksa tanda tangan. Register kosong menghasilkan [hold](decision-34.json) dengan kode 1. Pembuatan ulang templat pada jalur yang sama ditolak dengan kode 2. Tidak ada perubahan server. Pekerjaan kode untuk pemeriksaan di tabel selesai. Pengambilan telemetry langsung dan autentikasi dokumen tetap di luar fungsi alat offline.
