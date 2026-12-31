# Insiden dan permintaan sinkronisasi

31 Desember 2026 · Codex · API 0bab090 dan mobile 26d28ea dengan perubahan lokal. Lanjutan [monitoring 12](verification-12.md) memakai [indikator 32](verification-32.md). Pengujian lokal tanpa perangkat nyata atau pengiriman peringatan ke luar.

## Sumber dan kontrak

- Migrasi 0113_mobile_queue setelah 0112_shortages menyimpan laporan terakhir dalam personal_bindings.queue_report. Android mengirim jumlah dan usia tertua absensi menunggu setelah siklus sinkronisasi aplikasi aktif. Akses memakai POST /api/v1/devices/queue-report dengan token mobile yang memiliki ikatan aktif dan keluarga sesi sah. Server memeriksa ikatan dan organisasi. Tidak ada nama, koordinat, foto atau uraian kesalahan bebas dalam laporan.
- GET /api/v1/admin/mobile-config/health/{organization_id}/incidents memerlukan administrator berwenang pada organisasi, mengikuti cakupan tiket 12. Laporan dibagi menurut layanan dan nama kantor utama penempatan saat ini. Ini belum tentu lokasi pengambilan bukti. Laporan terakhir dapat tertinggal selama luring. Usia lebih dari satu jam menghasilkan SEV-2 per kelompok. Pemantauan langsung SOS tetap terpisah.
- POST /api/v1/admin/mobile-config/health/{organization_id}/retry/{ticket} memerlukan verifikasi tambahan baru. ID laporan acak tidak memberikan kewenangan. Server mengaudit permintaan dan memberi ID retry yang sama selama menunggu. Saat perangkat kembali aktif, laporan berikutnya memperoleh perintah dan menjalankan mekanisme sinkronisasi absensi biasa. Status requested berarti menunggu, attempted berarti perangkat telah mencoba. Empty hanya berarti perangkat melaporkan tidak ada antrean. Tetap periksa tanda terima dari server. Tidak ada penghapusan, paksaan mengulang penolakan bisnis atau pengesahan transaksi. Laporan kosong dengan retry ditampilkan sampai 24 jam setelah perubahan.
- Untuk sinyal teknis, arahkan MOBILE_PILOT_EXPORT_DIR pada direktori baca-saja milik operator di API. Sediakan berkas bernama UUID organisasi dengan akhiran .json sesuai skema Export tiket 32, maksimal 4 MiB, perbarui atomik dalam lima menit. Organisasi harus sesuai. Hanya agregat untuk kantor milik organisasi yang ditampilkan. Ketiadaan, ketidaksesuaian, keterlambatan dan sumber tidak lengkap ditandai pada panel. Jangan pakai data demo sebagai laporan produksi. Ambang memakai transaksi unik 10 menit terakhir, minimal 20 dan kegagalan teknis di atas 5%. Penolakan bisnis dikeluarkan. Sinyal kritis lain meliputi gangguan absensi, akses tanpa izin dan bukti hilang. Sinyal penyimpanan dan sertifikat masuk SEV-2. Versi lama SEV-4.

## Cara mengulang

```sh
scripts/test-isolated.sh tests/test_mobile_health.py -k 'snapshot or mobile_queue'
(cd frontend && npm test -- src/components/settings/mobile-health.test.tsx)
(cd frontend && npx eslint src/components/settings/mobile-health{,.test}.tsx && npx tsc --noEmit --incremental false)
(cd mobile && flutter test --no-pub -r expanded test/core/sync/queue_report_test.dart)
(cd mobile && flutter analyze --no-pub lib/core/sync/queue_report.dart lib/core/sync/foreground_sync.dart test/core/sync/queue_report_test.dart)
```

Uji siklus antrean PostGIS sementara lulus, termasuk ikatan salah, penolakan tanpa verifikasi baru, organisasi lain, pengulangan, koneksi pulih dan konfirmasi tanpa pengesahan. Uji Flutter 1/1 memastikan pemisahan pemilik dan penyaringan data. Uji Vitest 1/1 memeriksa pergantian organisasi dan status menunggu. TypeScript, ESLint, analisis Flutter dan Ruff bersih. Simulasi indikator tiket 32 dengan penolakan bisnis dan pengulangan menghasilkan 1/20 tanpa peringatan, 2/20 peringatan kritis.

## Batas operasional

Uji pengiriman perangkat, akses MFA admin sesungguhnya, kesegaran ekspor staging, beban polling, interupsi setelah kirim, peralihan akun dan latihan piket masih diperlukan. Ekspor disediakan operator. Belum ada pengirim otomatis ke kanal piket. Panel menyajikan ringkasan antrean absensi per ikatan, waktu kontak serta waktu dan kategori kendala percobaan terakhir tanpa rincian per item. Antrean lokal lain tidak dilaporkan. Jika laporan gagal, pantau manual dan pertahankan bukti sampai penerimaan dapat dicocokkan.

Pengulangan akhir pada PostGIS sementara lulus 2/2 dalam 35,52 detik dengan dua peringatan deprekasi. Uji tambahan memeriksa penolakan ekspor organisasi lain dan ekspor lama serta batas teknis 1/20 dan 2/20.


## Tambahan verifikasi akhir

Android melaporkan usia percobaan terbaru untuk transaksi yang masih menunggu dan kategori umum timeout, storage, receipt atau other. Server menghitung waktu perkiraan dari usia tersebut. Pesan asli tidak dikirim. Laporan tanpa dua bidang ini tetap diterima. Terapkan API dahulu karena versi sebelumnya menolak kolom asing. Uji ulang API terisolasi lulus 2/2 termasuk validasi kategori dan waktu, pengujian web gabungan 4/4, ESLint, TypeScript dan uji Flutter terfokus lulus. Analisis Flutter bersih.
