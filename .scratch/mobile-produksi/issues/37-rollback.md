# Latih rilis dan rollback lintas versi

Status: needs-triage

P0 · Fase 7 · Penanggung jawab usulan — Release + QA

Prasyarat langsung — [01](01-distribusi.md), [31](31-inti.md), [32](32-indikator.md)

## Tujuan dan kondisi awal

Alur pemulihan rilis lintas versi perlu dibuktikan. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [docs/PRODUCTION_DEPLOYMENT.md](../../../docs/PRODUCTION_DEPLOYMENT.md)

## Ruang lingkup dan kontrak

Jalankan pemeriksaan CI yang ada, migrasi maju pada database sekali pakai, instalasi staging dan rollback API kompatibel. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q65 — Terapkan CI/CD bertahap dengan lint, analisis, uji unit dan integrasi, pemeriksaan migrasi, build backend/web/mobile, staging, UAT, persetujuan, produksi, pemantauan dan rollback. Jaga kompatibilitas versi yang didukung, data dan antrean lama.
- Q71 — Otomatiskan analisis, tes Flutter, backend, web, integrasi, kontrak, migrasi, keamanan dan pengukuran performa sesuai perubahan. Gunakan data sintetis dan database sekali pakai untuk fixture destruktif.

## Uji dan kriteria penerimaan

- [ ] Kirim transaksi dari build terdahulu dan terkini sebelum serta sesudah pemulihan. Uji pembaruan tanpa menghapus antrean.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Gunakan perubahan aditif. Hentikan promosi dan pulihkan artefak sebelumnya, tanpa downgrade destruktif.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak latihan lokal · Jalankan migrasi maju di PostGIS sementara terverifikasi. Gunakan API kandidat dan snapshot Git 0bab090 secara bergantian pada skema yang sama. Kirim dan ulangi SOS sintetis. Periksa identitas transaksi, respons duplikat dan pembacaan antrean versi terdahulu. Tidak ada downgrade skema, perubahan endpoint, publikasi atau akses ponsel. Kecocokan satu rute belum membuktikan keamanan rollback produksi.

[Hasil latihan dan batas kompatibilitas](../verification-37.md).

Gelombang 9 · Persistensikan satu SOS yang belum pernah terkirim sebelum setiap pergantian API, uji pengiriman pertamanya sesudah pergantian, lalu ulangi transaksi. Tolak kehilangan atau perubahan antrean. [Hasil dan batas](../recovery-wave9.md).
