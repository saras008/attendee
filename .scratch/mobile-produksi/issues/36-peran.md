# Verifikasi tugas inti lima peran

Status: needs-triage

P0 · Fase 5 · Penanggung jawab usulan — Operasional + QA

Prasyarat langsung — [31](31-inti.md), [07](07-sos.md)

## Tujuan dan kondisi awal

Pekerjaan peserta berbeda antarpenugasan. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/test/features](../../../mobile/test/features)

## Ruang lingkup dan kontrak

Validasi alur utama kelima peran dengan fungsi yang tersedia. Perbaiki hanya penghalang kritis sebelum 15. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q1 — Security, Cleaning Service, Driver, Staff, dan Supervisor memakai satu aplikasi. Menu mengikuti penugasan dan kewenangan. Server tetap memeriksa akses dan lingkup organisasi.
- Q40 — Security melihat progres patroli, titik berikutnya, pemindaian, titik terlewat, waktu berikutnya dan alasan gagal pindai. Sediakan rute, tamu, serah terima, kejadian, riwayat dan SOS.
- Q41 — Kelompokkan tugas kebersihan per area dengan progres, instruksi, checklist, bukti sebelum dan sesudah sesuai aturan, kendala, inspeksi dan pengerjaan ulang. Sediakan temuan dan pencatatan material.
- Q42 — Utamakan perjalanan aktif dan order berikutnya. Sediakan riwayat, pemeriksaan kendaraan dan pelaporan kendala sesuai jenis penempatan. Minimalkan interaksi saat bergerak dan isi detail ketika berhenti aman.
- Q43 — Staff melihat absensi, jadwal, riwayat, saldo cuti, izin, koreksi, pengumuman, profil dan bantuan sesuai kebutuhan.
- Q44 — Pisahkan Saya dan Tim Saya untuk Supervisor. Ringkasan server mencakup kebutuhan, kehadiran, izin, persetujuan, inspeksi, pengganti dan kejadian dalam lingkup tugas.

## Uji dan kriteria penerimaan

- [ ] Uji R1–R5 termasuk bukti tertunda, perubahan kewenangan dan serah terima. Semua tugas inti dapat diselesaikan dan terhubung ke penugasan benar.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan gunakan peran admin untuk meloloskan tugas. Tahan pilot bila alur inti gagal.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum perubahan · R4 dan R5 memakai POST /api/v1/leave/requests, persetujuan atasan dan tinjauan absensi yang sudah ada. Pertahankan keputusan server atas lingkup, is_own_request, can_decide dan submitted_by_me. Uji ketukan beruntun, pergantian kewenangan saat konfirmasi dan pemisahan pemberi keputusan darurat. Tidak mengubah kontrak, antrean, atau skema.

31 Desember 2026 · [Hasil R1–R5](../verification-36.md). Lulus 83 tes Flutter termasuk tujuh tambahan, analisis terfokus bersih. Pencabutan akses dalam dialog persetujuan, pengiriman ganda dan penanda pengaju darurat diperbaiki. Verifikasi perangkat oleh pengguna dan pengujian menyeluruh lintas akun di staging masih terbuka.

Gelombang 9 · Pertahankan semua otorisasi di API. Gunakan akun petugas sintetis dan satu basis data sekali pakai untuk R1–R5. Simulasikan perubahan atasan antara membuka permohonan dan mengirim persetujuan. Atasan lama harus ditolak dan atasan baru hanya boleh meneruskan sekali ke HR. [Pengujian dan batas cakupan](../release-wave9.md).
