# Sesuaikan aktivitas dengan penugasan

Status: needs-triage

P1 · Fase 5 · Penanggung jawab usulan — Android + Operasional

Prasyarat langsung — [06](06-navigasi.md), [36](36-peran.md)

## Tujuan dan kondisi awal

Ikuti butir 40–44 dalam [spesifikasi](../spec.md).

Layar tugas telah terbagi menurut layanan. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/features/driver/presentation](../../../mobile/lib/features/driver/presentation), [mobile/lib/features/cleaning/presentation](../../../mobile/lib/features/cleaning/presentation), [mobile/lib/features/patrol/presentation](../../../mobile/lib/features/patrol/presentation)

## Ruang lingkup dan kontrak

Lengkapi progres, inspeksi, order, pintasan Staff dan pemisahan Saya serta Tim Saya sesuai Q40–44. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q40 — Security melihat progres patroli, titik berikutnya, pemindaian, titik terlewat, waktu berikutnya dan alasan gagal pindai. Sediakan rute, tamu, serah terima, kejadian, riwayat dan SOS.
- Q41 — Kelompokkan tugas kebersihan per area dengan progres, instruksi, checklist, bukti sebelum dan sesudah sesuai aturan, kendala, inspeksi dan pengerjaan ulang. Sediakan temuan dan pencatatan material.
- Q42 — Utamakan perjalanan aktif dan order berikutnya. Sediakan riwayat, pemeriksaan kendaraan dan pelaporan kendala sesuai jenis penempatan. Minimalkan interaksi saat bergerak dan isi detail ketika berhenti aman.
- Q43 — Staff melihat absensi, jadwal, riwayat, saldo cuti, izin, koreksi, pengumuman, profil dan bantuan sesuai kebutuhan.
- Q44 — Pisahkan Saya dan Tim Saya untuk Supervisor. Ringkasan server mencakup kebutuhan, kehadiran, izin, persetujuan, inspeksi, pengganti dan kejadian dalam lingkup tugas.

## Uji dan kriteria penerimaan

- [ ] Ulangi lima skenario peran dalam matriks. Ganti lokasi dan peran di tengah sesi, periksa tampilan dan otorisasi ulang.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Hindari masukan ketika kendaraan bergerak. Kembali ke alur inti yang lolos 36.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · Hanya pembacaan kontrak GET yang sudah ada untuk rute, dashboard Cleaning, dashboard Driver serta status tim. Data terbaru dibatasi sesi, hak, layanan dan lokasi. Menu memakai MobileMenu dan validasi router yang sudah berlaku. Tiada perubahan skema, izin server, muatan tulis atau pengiriman otomatis. Bila ringkasan gagal, sediakan coba lagi dan pertahankan pintasan yang diizinkan. Tindakan kendaraan hanya saat berhenti aman.

[Hasil uji, cakupan dan batas penerimaan](../verification-15.md).
