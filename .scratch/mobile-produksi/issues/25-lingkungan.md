# Pisahkan lingkungan aplikasi

Status: ready-for-human

P0 · Fase 2 · Penanggung jawab usulan — Infrastruktur

Prasyarat langsung — [28](28-audit.md)

## Tujuan dan kondisi awal

Ikuti butir 63 dalam [spesifikasi](../spec.md).

Runbook memakai satu server dan deployment manual. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [docker-compose.prod.yml](../../../docker-compose.prod.yml), [docs/PRODUCTION_DEPLOYMENT.md](../../../docs/PRODUCTION_DEPLOYMENT.md)

## Ruang lingkup dan kontrak

Dokumentasikan pemisahan endpoint, package ID, bucket, database, Redis, Firebase dan kredensial. Siapkan staging terpisah. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q63 — Pisahkan development, staging dan production termasuk database, foto, kredensial, Firebase dan API. Bedakan identitas visual serta package ID staging.

## Uji dan kriteria penerimaan

- [x] Periksa identitas build dan rute lewat konfigurasi tersanitasi. Buktikan staging tidak memakai sumber produksi tanpa menulis ke produksi.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan salin data nyata. Putus integrasi staging yang salah arah dan rotasi rahasia jika terpapar.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil dan batas verifikasi lokal](../verification-25.md) · [Runbook](../../../docs/mobile-staging.md) · [Progres](../progress.md).

## Comments

31 Desember 2026 · Codex memverifikasi isolasi lokal dan reproduksi APK dari ZIP. Status triage tetap terpisah dari penyelesaian. CI remote menunggu sinkronisasi revisi yang disetujui.

Gelombang 8 · [Pemeriksaan startup dan login](../integration-wave8.md) menolak kredensial yang tidak dapat dipakai untuk masuk. Alamat bootstrap sintetis dipisahkan untuk dashboard dan mobile. Akun lama tidak ditimpa.
