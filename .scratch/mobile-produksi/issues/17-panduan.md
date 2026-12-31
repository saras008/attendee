# Sediakan panduan pertama dan bantuan ulang

Status: needs-triage

P1 · Fase 5 · Penanggung jawab usulan — Android + UX

Prasyarat langsung — [06](06-navigasi.md)

## Tujuan dan kondisi awal

Ikuti butir 46 dalam [spesifikasi](../spec.md).

Panduan lintas peran perlu disambungkan ke login dan bantuan. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/features/profile](../../../mobile/lib/features/profile), [mobile/lib/features/auth](../../../mobile/lib/features/auth)

## Ruang lingkup dan kontrak

Sediakan maksimal empat tahap dengan bantuan ulang, izin kontekstual dan status perangkat. Tidak termasuk perluasan produksi tanpa keputusan 35.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q46 — Panduan awal maksimal empat tahap meliputi fungsi, izin dan privasi, kesiapan akun dan perangkat, serta absensi dan pekerjaan. Minta izin saat diperlukan. Panduan dapat dibuka kembali melalui bantuan.

## Uji dan kriteria penerimaan

- [x] Simulasi instal baru, tolak izin lalu pulihkan, ulangi panduan. Verifikasi petugas dapat melanjutkan tanpa mengulang tahap yang selesai.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan anggap melewati panduan sebagai persetujuan privasi. Pulihkan akses bantuan langsung.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil otomatis dan batas pengujian](../verification-17.md). Penutupan formal menunggu tiket 06.

## Comments

Kontrak sebelum implementasi · Tidak ada perubahan API atau persetujuan. Gunakan sesi, GET /devices/me dan status izin Android yang ada. Simpan hanya posisi tahap dan pilihan melanjutkan nanti di penyimpanan aman lokal per organisasi dan akun. Tautan /guide memerlukan sesi. Biarkan laporan masalah dapat dibuka langsung.
