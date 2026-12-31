# Kendalikan versi dan peluncuran bertahap

Status: needs-triage

P1 · Fase 6 · Penanggung jawab usulan — Release + API

Prasyarat langsung — [01](01-distribusi.md), [19](19-konfigurasi.md)

## Tujuan dan kondisi awal

Ikuti butir 28–29 dalam [spesifikasi](../spec.md).

Versi instalasi tersedia sebagai metadata. Kebijakan minimum belum ditemukan. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [app/api/v1/config.py](../../../app/api/v1/config.py), [mobile/lib/core/config/feature_flags.dart](../../../mobile/lib/core/config/feature_flags.dart)

## Ruang lingkup dan kontrak

Usulkan respons versi berisi build minimum, anjuran, operasi dibatasi dan tujuan resmi. Terapkan di server dan UI. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q28 — Server menentukan versi terkini, opsional, disarankan dengan pengingat berkala, atau wajib untuk operasi yang tidak kompatibel. Uji pemulihan antrean dan bukti lama sebelum mewajibkan versi. Pembatasan keamanan kritis dapat berlaku segera.
- Q29 — Uji internal lalu pilot tertutup, kemudian perluas 5%, 20%, 50%, 100%. Hentikan perluasan bila crash meningkat, bukti hilang atau ada masalah autentikasi dan absensi. Sediakan penonaktifan fitur dari server dengan kontrol keamanan tetap berlaku.

## Uji dan kriteria penerimaan

- [ ] Uji empat status, offline, nomor batas, build lama dengan antrean tertunda dan pembatasan kritis. Simulasikan 5/20/50/100%.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Batasi perubahan ke Super Admin. Hentikan distribusi dan pulihkan aturan kompatibel tanpa mengizinkan versi berbahaya.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · Revisi platform 19 menambah nilai string latest_build, recommended_build, minimum_build, critical_build dan rollout_percent. Pengaturan hanya melalui simulasi, verifikasi, tinjauan dan audit Super Admin. GET /config/mobile menambah update berisi status, ambang, tujuan resmi dan operasi yang dibatasi. HTTP 426 hanya untuk pembuatan sesi masuk baru yang tidak kompatibel, tanpa menghapus antrean atau menghalangi pulang dan SOS. Pembatasan memakai build hasil atestasi pada instalasi terikat, bukan header klien. Migrasi 0108 menambah kolom nullable. Tanpa aturan baru perilaku lama dipertahankan.

[Hasil dan batas verifikasi](../verification-10.md).
