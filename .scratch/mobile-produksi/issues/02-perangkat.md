# Uji akses perangkat selama migrasi

Status: needs-triage

P0 · Fase 2 · Penanggung jawab usulan — Backend + Android

Prasyarat langsung — [25](25-lingkungan.md), [08](08-keamanan.md)

## Tujuan dan kondisi awal

Selaraskan konfigurasi aplikasi dan server. Uji login lama dan bertanda tangan, pendaftaran, kehilangan, dan penggantian sesuai ADR 0007–0012. Pertahankan pembatasan produksi hingga syarat aktivasi terpenuhi.

Lihat [spesifikasi pilot](../spec.md).

Registrasi dan penggantian dibatasi di produksi. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [app/services/device_proofs.py](../../../app/services/device_proofs.py), [mobile/lib/core/device/device_identity.dart](../../../mobile/lib/core/device/device_identity.dart), [tests/test_device_proofs.py](../../../tests/test_device_proofs.py)

## Ruang lingkup dan kontrak

Selaraskan tantangan, tanda tangan, pemindahan dan pemulihan dengan ADR 0007–0012. Siapkan aktivasi terbatas per kelompok setelah persetujuan. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q5 — Pertahankan satu perangkat pribadi terdaftar per akun, verifikasi wajah, GPS, penggantian terkendali, pemulihan akses perangkat, dan kehadiran darurat sesuai ADR 0007–0012. Mode kios mengikuti ADR 0011.
- Q19 — Terapkan Play Integrity bertahap sesuai ADR 0008. Izinkan opsi pengembang, tinjau indikasi root, evaluasi perangkat lama, tolak GPS palsu sesuai kebijakan. Setelah evaluasi, blokir operasi sensitif pada aplikasi terbukti dimodifikasi dan blokir emulator tanpa izin. Server memutuskan akses.
- Q54 — Tangguhkan perangkat hilang, verifikasi identitas, tinjau permintaan melalui HR, setujui dan aktifkan pengganti lalu kirim pemberitahuan keamanan. Tampilkan alasan, status, riwayat, bukti dan tindakan sesuai izin. Ikuti ADR 0009–0010 termasuk batas pemindahan mandiri sekali dalam 30 hari.

## Uji dan kriteria penerimaan

- [ ] Uji akun lama dan migrasi, instalasi ulang, perangkat kedua dan hilang. Tolak login lama akun migrasi. Pastikan sesi web terpisah.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Pertahankan penolakan produksi di luar kelompok. Hentikan pendaftaran baru tanpa menurunkan akun terverifikasi ke UUID.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil otomatis, APK, batas verifikasi dan reproduksi](../verification-02.md) · [Progres](../progress.md). Uji fisik dua perangkat belum dilakukan.

## Comments

Kontrak sebelum implementasi — staging memerlukan jadwal eksplisit per organisasi dan kantor utama untuk registrasi dan penggantian. Mulai hari ke-14 setelah waktu aktivasi, login tanpa lingkup ditolak 403 dan akses serta refresh lama ditolak 401. Login bertanda tangan akun terikat dan sesi web berlingkup tetap tersedia. Tidak ada perubahan payload, skema, atau izin produksi. Kelompok uji sintetis tidak memberikan izin pilot.
