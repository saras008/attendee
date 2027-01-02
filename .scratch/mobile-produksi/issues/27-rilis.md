# Otomatiskan pemeriksaan rilis dan uji rollback

Status: needs-triage

P1 · Fase 7 · Penanggung jawab usulan — Release + QA

Prasyarat langsung — [37](37-rollback.md), [10](10-pembaruan.md)

## Tujuan dan kondisi awal

Ikuti butir 65 dalam [spesifikasi](../spec.md).

CI menjalankan pengujian backend, frontend, Flutter dan keamanan. Deployment masih manual. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [.github/workflows/ci.yml](../../../.github/workflows/ci.yml)

## Ruang lingkup dan kontrak

Hubungkan hasil analisis, tes, migrasi, artefak, staging dan persetujuan. Pisahkan hak publikasi dari build. Tidak termasuk perluasan produksi tanpa keputusan 35.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q65 — Terapkan CI/CD bertahap dengan lint, analisis, uji unit dan integrasi, pemeriksaan migrasi, build backend/web/mobile, staging, UAT, persetujuan, produksi, pemantauan dan rollback. Jaga kompatibilitas versi yang didukung, data dan antrean lama.
- Q71 — Otomatiskan analisis, tes Flutter, backend, web, integrasi, kontrak, migrasi, keamanan dan pengukuran performa sesuai perubahan. Gunakan data sintetis dan database sekali pakai untuk fixture destruktif.
- Q80 — Baca konteks dan ADR, audit implementasi, perbarui tiket, tetapkan penerimaan, uji perilaku baru lalu implementasikan, verifikasi regresi dan keamanan, dokumentasikan hasil. Pertahankan kompatibilitas.

## Uji dan kriteria penerimaan

- [ ] Buat pemeriksaan gagal di cabang uji. Pastikan promosi berhenti. Ulangi rollback kompatibel dengan versi lama.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Hindari rahasia di log dan rilis otomatis tanpa persetujuan. Pertahankan prosedur manual 37.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · CI baca-saja menjalankan pekerjaan backend, frontend, mobile, keamanan, build dan rollback sementara. Bukti CI mengikat revisi induk dan submodul. Pemeriksa lokal mencocokkan pasangan APK/AAB staging terverifikasi, sidik sertifikat staging tepercaya, hasil UAT 33 dan revisi dengan bukti CI. Permintaan tinjauan manual dibatasi main dan lingkungan persetujuan terpisah. Kegagalan, hasil kosong atau revisi berbeda menahan proses. Tidak ada hak publikasi, perubahan API atau persetujuan produksi otomatis.

[Hasil latihan dan prosedur tinjauan](../verification-27.md).

[Gelombang 15](../regression-wave15.md) · Perintah CI dan pengikatan dua persetujuan diuji lokal. Jalankan pipeline resmi untuk kandidat.

[Gelombang 16 · Audit deployment dan login 2FA](../deploy-wave16.md).

[Gelombang 17](../handoff-wave17.md) · Paket deployment offline dan lembar keputusan 24 baris tersedia. Seluruh persetujuan masih tertahan.

[Gelombang 18](../audit-wave18.md) · Audit lokal dan pemeriksaan deployment selesai. Rilis ditahan.
