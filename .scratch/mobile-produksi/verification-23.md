# Tiket 23 — pusat bantuan internal

31 Desember 2026 · Codex · basis 0bab090 dengan perubahan lokal · [Kontrak](issues/23-tiket.md) · [Akses](verification-20.md)

## Penggunaan dan izin

Buka Pusat Bantuan dari portal atau Aplikasi Mobile → Laporan masalah. Pilih kategori, tulis kendala dan kirim. Salin nomor MB dari detail. Petugas dapat membaca laporan sendiri, membalas tiket terbuka dan membuka kembali tiket selesai. Setiap perubahan status membutuhkan pesan. Gunakan jalur koreksi dan SOS secara terpisah.

Antrean penanganan memerlukan sesi web di staging dan produksi. Super Admin bekerja dalam organisasi sesi. HR tingkat organisasi dan supervisor memerlukan izin tambahan. SUPPORT_HANDLERS adalah objek JSON yang memetakan UUID organisasi ke daftar UUID pengguna. Bawaan kosong. Setelah perubahan konfigurasi, muat ulang seluruh proses API karena pengaturan disimpan per proses. Peran, hubungan atasan dan kantor utama diperiksa pada setiap permintaan. Supervisor hanya menangani bawahan langsung sesuai batas lokasi tiket 20. Pelapor tidak dapat mengambil laporan sendiri.

Ambil tiket untuk menjadi penanggung jawab. Pilih prioritas lalu ubah status dari Ditugaskan ke Diproses. Gunakan Menunggu petugas bila perlu dan kembalikan ke Diproses sebelum Selesai. Dibuka kembali kembali ke Diproses dengan pemilik sebelumnya. Tindakan penanganan memerlukan MFA baru. Waktu selesai tersimpan dalam riwayat meskipun tiket dibuka kembali. Belum ada pengalihan pemilik bila penanggung jawab kehilangan akses.

## Integrasi dan pemulihan

- Gunakan GET /api/v1/support/tickets/access untuk menentukan visibilitas antrean. Daftar berisi maksimal 50 tiket per halaman dengan offset. Detail memuat riwayat, revisi dan tindakan yang diizinkan. Aplikasi Android pada tiket 13 menggunakan jalur pelapor tanpa queue.
- Simpan request_id UUID yang sama saat mengulangi operasi yang belum dikonfirmasi. Web mempertahankan ID selama formulir yang sama terbuka. Periksa daftar sebelum mengirim ulang setelah memuat ulang halaman. Untuk konflik revisi, muat detail terbaru dan buat operasi baru. Audit mencatat metadata tanpa isi pesan. Percakapan disimpan di database internal. Tidak ada pengiriman eksternal.
- Urutan pemasangan adalah migrasi 0105 setelah 0104, API lalu web. Untuk penghentian penulisan set SUPPORT_WRITES_ENABLED=false dan muat ulang proses API. Pertahankan tabel untuk membaca riwayat. Downgrade menghapus riwayat sehingga hanya untuk skema uji.

## Verifikasi lokal

```sh
scripts/test-isolated.sh tests/test_support.py tests/test_api_contract.py
.venv/bin/ruff check tests/test_support.py migrations/versions/0105_support.py app/api/v1/endpoints/support.py
cd frontend
node_modules/.bin/vitest run src/components/settings/support-desk.test.tsx src/lib/auth/permissions.test.ts
node_modules/.bin/tsc --noEmit --incremental false
node_modules/.bin/eslint src/components/settings/support-desk*.tsx 'src/app/(portal)/support/page.tsx'
```

Web lulus 23 uji termasuk dua uji komponen bantuan. Percobaan ulang memakai ID sama, tombol mengikuti kewenangan dan tindakan admin memanggil verifikasi. TypeScript, ESLint dan Ruff lulus. Belum ada uji browser menyeluruh, deployment atau pengujian perangkat fisik. Penutupan formal menunggu tiket 20.

API lulus 6 uji di PostGIS sementara dengan dua peringatan deprekasi pustaka. Sesi mobile bertanda tangan dan sesi web dengan autentikator sintetis melewati enam status. Pengulangan buat dan balas tidak menggandakan data, konflik revisi dan transisi ilegal ditolak. Jumlah SOS dan koreksi tetap nol. Akses pihak lain dan organisasi lain ditolak. Supervisor baru dapat membaca setelah menjadi atasan langsung, lalu kehilangan akses setelah izin dicabut dalam pengaturan proses uji. Pembatasan tulis mempertahankan akses baca. Migrasi naik dan turun lulus di skema sekali pakai.
