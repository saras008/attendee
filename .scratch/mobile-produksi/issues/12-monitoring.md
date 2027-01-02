# Pantau kesehatan aplikasi per organisasi

Status: needs-triage

P1 · Fase 6 · Penanggung jawab usulan — Web + API

Prasyarat langsung — [32](32-indikator.md), [19](19-konfigurasi.md)

## Tujuan dan kondisi awal

Ikuti butir 31 dalam [spesifikasi](../spec.md).

Direktori perangkat tersedia, kesegaran laporan perlu dibedakan. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [frontend/src/components/settings/device-management.tsx](../../../frontend/src/components/settings/device-management.tsx), [docs/adr/0029-pembaruan-ringkasan.md](../../../docs/adr/0029-pembaruan-ringkasan.md)

## Ruang lingkup dan kontrak

Gabungkan agregat versi, aktivitas 24 jam, kegagalan dan usia antrean per lingkup. Sertakan waktu sumber dan status tidak tersedia. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q31 — Tambahkan Monitoring Aplikasi Mobile di web untuk Super Admin dan admin organisasi sesuai lingkup server. Tampilkan perangkat aktif, adopsi versi, sesi bebas crash, keberhasilan absensi, antrean tertunda, kegagalan sinkronisasi, masalah per lokasi dan waktu laporan terakhir.
- Q56 — Tampilkan SOS dalam lima detik sesuai ADR 0029, perbarui masalah kritis tiap 30 detik, statistik operasional tiap lima menit dan tren secara berkala. Tampilkan waktu laporan terakhir.
- Q58 — Batasi pemantauan antrean pada jumlah, jenis, usia tertua, percobaan terakhir, kategori kesalahan, kontak terakhir dan penyelesaian. Admin boleh meminta percobaan ulang saat terhubung tanpa menghapus antrean atau mengesahkan penerimaan.

## Uji dan kriteria penerimaan

- [ ] Bandingkan dua organisasi sintetis, putus satu sumber. Ringkasan lain tetap mutakhir, angka tidak tersedia tidak menjadi nol.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan inferensi kondisi HP offline. Sembunyikan panel bermasalah tanpa mengganggu SOS.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · GET /admin/mobile-config/health/{organization_id}/{source} melalui BFF, source devices, attendance atau sync. Admin organisasi tanpa pembatas kantor dan Super Admin. 403 tanpa peran, 404 untuk organisasi di luar lingkup atau dihapus, 503 untuk sumber gagal. Agregat saja, tanpa ID perangkat, pengguna, alasan bebas, koordinat maupun berkas. Jendela 24 jam berdasarkan waktu server kecuali kasus sinkronisasi yang masih terbuka. Tampilkan waktu pemeriksaan terpisah dari waktu laporan sumber. Crashlytics dan antrean lokal yang tidak teramati tetap null. Tidak ada perubahan skema atau operasi tulis.

[Bukti dan batas pengujian 12](../verification-12.md). Status berjalan hingga sumber antrean lokal, crash dan verifikasi lingkungan tersedia.

Gelombang 8 sebelum implementasi · GET devices tetap memakai peran dan lingkup organisasi yang sama. Isi crash_free_percent dari pengukuran 32 dengan tambahan diagnostics opsional berisi start, end, reported_at, measured, sessions. Data tidak tersedia bila sampel kosong, organisasi atau kantor tidak sesuai, waktu terlalu lama atau sumber hilang. Tidak ada ID sesi atau data petugas. Web lama tetap dapat membaca persentase.
