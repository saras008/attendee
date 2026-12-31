# Bedakan penerimaan SOS dan sediakan panggilan lokasi

Status: ready-for-agent

P0 · Fase 5 · Penanggung jawab usulan — Operasional + Android

Prasyarat langsung — [03](03-luring.md), [31](31-inti.md)

## Tujuan dan kondisi awal

Ikuti butir 17 dalam [spesifikasi](../spec.md). Uji alur sesuai kewenangan pengguna dan lokasi.

SOS memiliki antrean lokal dan status operator. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/features/emergency/presentation/sos_screen.dart](../../../mobile/lib/features/emergency/presentation/sos_screen.dart), [mobile/test/features/emergency](../../../mobile/test/features/emergency)

## Ruang lingkup dan kontrak

Pisahkan empat tahap Q17, pertahankan status akhir dan akses telepon lokasi. Ambil kontak yang disahkan untuk lokasi pilot saat daring. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q17 — Bedakan SOS Belum terkirim, Terkirim, Diterima petugas dan Ditangani. Sediakan tombol telepon ke nomor operasional darurat lokasi yang diatur perusahaan.
- Q56 — Tampilkan SOS dalam lima detik sesuai ADR 0029, perbarui masalah kritis tiap 30 detik, statistik operasional tiap lima menit dan tren secara berkala. Tampilkan waktu laporan terakhir.

## Uji dan kriteria penerimaan

- [ ] Simulasikan putus, kirim ulang, konfirmasi dan penanganan operator. Satu SOS, tampil di ringkasan ≤5 detik sejak server menerima. Uji kontak kosong tanpa panggilan nyata.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan klaim bantuan tiba. Pertahankan jalur telepon dan server saat push mati.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Lihat [verifikasi 07](../verification-07.md). Pengiriman langsung dan pengukuran menyeluruh masih terbuka.

## Comments

Kontrak sebelum implementasi — gunakan GET /config/mobile dan daftar SOS saat ini, tanpa perubahan API, skema maupun otorisasi. Kontak kosong, tidak valid atau berbeda lokasi tidak boleh membuka dialer. Android memakai ACTION_DIAL tanpa izin panggilan langsung.

Tambahan kontrak Q56 sebelum implementasi web — GET /admin/dashboard/sos untuk jumlah SOS Guard aktif dan waktu penerimaan terakhir saja. Hak Ringkasan dan cakupan komando diperiksa di server. Filter organisasi, lokasi dan layanan mengikuti Ringkasan. Akses di luar cakupan ditolak 403. Jalur tambahan tidak mengubah respons lama. Gunakan polling khusus tiga detik sebagai jalur sementara tanpa push, ukur terpisah dari statistik.
