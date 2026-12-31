# Tiket 19 — pengaturan dan simulasi mobile

31 Desember 2026 · Codex · basis 0bab090 dengan perubahan lokal · [Tiket](issues/19-konfigurasi.md) · [Akses](verification-20.md)

## Cara memakai

Buka Aplikasi Mobile, pilih lingkup, ubah nilai atau pilih Warisi, isi alasan lalu simulasikan. Periksa selisih dan jumlah petugas aktif, lokasi serta penugasan yang sedang atau akan berlangsung. Jumlah menunjukkan cakupan potensial, termasuk orang yang mungkin sudah dibatasi induk. Verifikasi ulang untuk menerapkan. Bila persetujuan independen berlaku, admin kedua meninjau di Pusat keamanan. Pembuat mengulangi penerapan yang sama setelah disetujui. Bila revisi, alasan, isi, induk atau jumlah berubah, lakukan simulasi ulang.

Untuk pemulihan, isi alasan dan simulasikan versi di riwayat atau versi bawaan kosong. Langkah akses dan persetujuan sama. Server menambah versi baru saat penerapan dan menjaga versi lama serta audit. Tidak ada aktivasi terjadwal.

## Batas dan kompatibilitas

- Admin organisasi mengikuti require_org_admin dan admin_scope tiket 20, yaitu hr_admin tingkat organisasi. Peran lokasi atau supervisor saja tidak cukup. Super Admin memegang platform. API membaca PostgreSQL tanpa cache dan mengirim no-store.
- Platform → organisasi → layanan → lokasi. Nilai nonaktif dari induk tetap mengikat. Pratinjau administratif hanya menghitung rantai lingkup terpilih. GET /api/v1/config/mobile menggabungkan layanan dan lokasi penugasan aktif milik pengguna. Jika kosong, gunakan layanan petugas dan lokasi terdaftar. Saat beberapa lokasi berlaku, pembatasan digabungkan dan nomor darurat tunggal tidak ditampilkan.
- Konfigurasi merupakan batas fitur tambahan. Otorisasi operasi, aktivasi Driver, kebijakan absensi per aturan ADR 0014 dan flag keamanan tetap diperiksa oleh layanan masing-masing. Penonaktifan absensi membatasi masuk dan mempertahankan akses pulang. Uji sebelum pembatasan operasional, terutama SOS dan transaksi luring yang belum tersinkron.
- Terapkan migrasi 0103 sebelum API lalu web. Biarkan tabel tersedia saat mengembalikan kode. Downgrade menghapus riwayat sehingga hanya diuji di skema sementara. Tidak ada perubahan produksi atau persetujuan tiket 35.

## Hasil yang dapat diulang

PostGIS 16 sementara, data sintetis, tanpa ponsel. Jalankan dari akar proyek.

```sh
scripts/test-isolated.sh tests/test_mobile_config.py tests/test_device_replacements.py tests/test_api_contract.py
scripts/test-isolated.sh tests/test_mobile_config.py tests/test_independent_review.py
cd frontend
node_modules/.bin/vitest run src/components/settings/mobile-settings.test.tsx src/components/settings/device-management.test.tsx src/lib/auth/permissions.test.ts
node_modules/.bin/tsc --noEmit --incremental false
```

- Regresi sesi, kontrak dan perangkat lulus 12 uji. Rangkaian konfigurasi dan persetujuan lulus 6 uji termasuk autentikator web sintetis. Migrasi 0103 naik dan turun lulus terpisah setelah penambahan tes. Rangkaian tumpang tindih. Ada peringatan deprekasi pustaka uji.
- Dua organisasi terisolasi, revisi usang dan pemulihan lintas lingkup ditolak. Token mobile bertanda tangan yang sama kehilangan akses cuti setelah perubahan lokasi. Pembatasan patroli layanan tetap berlaku. Uji logika konfigurasi menggunakan pengganti MFA untuk jalur positif terisolasi. Uji persetujuan web memakai sesi WebAuthn sintetis, menolak pembuat dan organisasi lain, menerima peninjau sah dan menolak penerapan ulang.
- Web lulus 30 uji termasuk navigasi per peran, pembatalan simulasi lama, pemulihan bawaan dan panggilan verifikasi. TypeScript, ESLint komponen baru dan Ruff modul baru lulus. Belum ada uji browser menyeluruh.

## Sisa pekerjaan

Penutupan formal menunggu tiket 20. Versi minimum dan nama tampilan tersedia sebagai data konfigurasi. Penegakan versi dan penerapan identitas di aplikasi mengikuti tiket 10 dan 18. Halaman memakai kesehatan sistem dan data perangkat yang sudah tersedia, termasuk versi, sinkronisasi terakhir, pemberitahuan dan laporan supervisor. Telemetri per organisasi dan laporan masalah lengkap mengikuti tiket 12 dan 23. Verifikasi fisik tiket 05 tetap ditunda.
