# Panduan operator · Keputusan awal TAHAN

Paket ini hanya berisi panduan dan lembar kerja. Tidak ada APK, data karyawan, kredensial, konfigurasi siap pakai atau izin rilis. Jalankan perintah operasional hanya dari checkout resmi pada host yang ditentukan. Tautan ke berkas di luar paket merujuk repositori resmi.

## 1. Periksa paket

Cocokkan SHA-256 ZIP dengan nilai dari koordinator melalui kanal tepercaya. Setelah ekstraksi, jalankan `shasum -a 256 -c SHA256SUMS` di macOS atau `sha256sum -c SHA256SUMS` di Linux. Gunakan salinan terpisah untuk mencatat hasil. Simpan dokumen dan bukti di penyimpanan privat.

## 2. Pilih jalur bersama Ops

- Baca [persyaratan keamanan](PRODUCTION_HARDENING.md) dan [checklist](checklist.md). Cocokkan revisi API, submodul mobile, bukti CI, hash kandidat dan persetujuan independen.
- Untuk Compose primer dan standby, ikuti [deployment](PRODUCTION_DEPLOYMENT.md) dan [replika](production-replica.md). Untuk topologi klaster gunakan [panduan klaster](CLUSTER_DEPLOYMENT.md) tersendiri. Jangan mencampur prosedur atau memakai Compose development.
- Sebelum pekerjaan pada host, periksa cadangan dan latihan pemulihan sesuai [runbook](BACKUP_RESTORE_RUNBOOK.md) dan [tanda terima](mobile-receipts.md). Target kehilangan data maksimal 15 menit dan pemulihan maksimal dua jam. Pemulihan lokal saja belum memenuhi uji lintas host.

## 3. Periksa domain dan login pertama

Origin yang dituju adalah `https://attendance.griyaresikmandiri.com` tanpa garis miring akhir. Semua domain contoh dalam panduan harus diganti dengan host yang disetujui. Untuk Compose primer gunakan `--expected-origin` di setiap tahap. Sebelum DNS dan TLS tersedia, hanya lakukan pemeriksaan offline. Jangan membuka akses publik berdasarkan hasil simulasi.

Setelah Ops memverifikasi DNS, rantai TLS, redirect HTTPS, waktu server, kesiapan API dan jalur BFF, uji dari browser yang diizinkan. Daftarkan passkey admin, ganti sandi awal, keluar, lalu masuk lagi menggunakan tantangan baru. Pastikan akses dan organisasi sesuai. Periksa atribut cookie tanpa menyalin nilainya. Jika gagal, tahan akses umum dan periksa origin build serta runtime web, CORS, MFA, identitas bootstrap dan proxy. Jangan menonaktifkan MFA atau menginisialisasi ulang volume.

## 4. Catat dan putuskan

Gunakan satu salinan keputusan.csv per kandidat. Rekam revisi penuh, SHA-256 APK, fungsi peninjau, waktu dengan zona dan kode bukti anonim. Jangan menulis alamat pribadi, token, kunci, foto atau koordinat. Status yang tersedia adalah tertahan, gagal dan lulus. Bukti tidak lengkap tetap tertahan.

- A1–A8 harus disahkan sebelum pilot. Masukkan hasil UAT dari kandidat staging resmi yang sama. Hasil latihan tidak sah.
- B1–B4 memerlukan hasil pilot 14 hari dan persetujuan perluasan.
- C1–C3 diulang untuk 5%, 20%, 50% dan 100%. Bila ada kegagalan, hentikan kenaikan, pertahankan antrean serta bukti, dan eskalasikan ke Ops. Gunakan prosedur pemulihan yang sudah diuji. Hindari downgrade skema destruktif.

CSV merupakan catatan koordinasi. Keputusan resmi tetap melalui pemeriksa tiket 34, 04 dan 35 serta peninjau berwenang.
