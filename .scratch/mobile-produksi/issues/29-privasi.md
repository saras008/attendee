# Tutup celah privasi dan validasi biometrik

Status: ready-for-human

P0 · Fase 2 · Penanggung jawab usulan — Privasi + HR + Keamanan

Prasyarat langsung — [28](28-audit.md)

## Tujuan dan kondisi awal

Dokumen mencatat celah retensi dan ketiadaan laporan validasi. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [docs/PRODUCTION_HARDENING.md](../../../docs/PRODUCTION_HARDENING.md), [app/biometrics](../../../app/biometrics)

## Ruang lingkup dan kontrak

Petakan tujuan, persetujuan, penghapusan, penahanan sah dan akses untuk selfie, template, GPS dan audit. Verifikasi kontrol serta protokol pengujian wajah. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q9 — Pandu pencahayaan dan posisi wajah. Setelah tiga kegagalan, jeda 60 detik. Jika berulang, tawarkan bantuan supervisor dan pengajuan pembaruan wajah melalui HR. Kegagalan saja tidak mengunci akun permanen.
- Q21 — Enkripsi data sensitif, samarkan pratinjau aplikasi dan batasi tangkapan layar biometrik serta identitas sensitif. Hindari token, koordinat dan data wajah di log. Ikuti ADR 0025 untuk arsip pribadi tanpa penyimpanan otomatis ke galeri.
- Q73 — Pertahankan pembatasan biometrik produksi hingga persetujuan, retensi, penghapusan, penahanan sah, validasi wajah, keaktifan dan alternatif operasional terbukti sesuai [panduan produksi](../../../docs/PRODUCTION_HARDENING.md).

## Uji dan kriteria penerimaan

- [ ] Uji kedaluwarsa sintetis, penolakan persetujuan, pemeriksaan keaktifan dan kesalahan terima/tolak terhadap ambang yang disahkan pemilik risiko. Lampirkan hasil dan persetujuan.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Tanpa persetujuan atau validasi, tetap nonaktif di produksi. Jangan masukkan dataset identitas ke tiket.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Verifikasi teknis dan bukti tersanitasi](../verification-29.md). [Protokol evaluasi](../../../docs/mobile-privacy-validation.md). Belum ada ambang yang disahkan atau laporan lapangan. Biometrik produksi tetap dinonaktifkan.

## Comments

Kontrak sebelum implementasi — perluas POST /privacy/cases dengan jenis face_consent, referensi bukti eksternal dan batas waktu wajib melalui review_at. Persetujuan umum tidak mengizinkan biometrik. Pertahankan akses web petugas privasi dan verifikasi ulang. Penarikan membatalkan penggunaan dan menjadwalkan penghapusan template saat tidak ditahan. Sesi tanpa izin aktif ditolak 409. Tiga penolakan verifikasi beruntun memicu 429 selama 60 detik. Tidak ada endpoint baru atau perubahan skema. Produksi tetap nonaktif tanpa keputusan pemilik risiko.

Tambahan sebelum perubahan register — jenis face_refusal mencatat bukti penolakan tanpa perlu membuat persetujuan sebelumnya. Hentikan juga izin lama saat ada penolakan baru. Izin baru membutuhkan pendaftaran wajah baru. Saat restore, bandingkan register, profil, template dan skor upaya untuk mencegah pemulihan izin atau data yang sudah dihapus.

Gelombang 9 · Tambahkan pemeriksaan agregat lintas kelompok sesuai rencana evaluasi yang telah ditentukan. Tolak kelompok hilang atau ganda dan masukan di luar skema. Pertahankan hasil per kelompok untuk semua metrik, termasuk dukungan sampel minimum dan batas atas Wilson. Tanpa data identitas, persetujuan otomatis atau perubahan konfigurasi.

[Hasil gelombang 9](../security-wave9.md) · Pengujian lokal lulus. Persetujuan dan validasi independen tetap terbuka.
