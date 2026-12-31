# Siapkan distribusi Android

Status: needs-triage

P0 · Fase 6 · Penanggung jawab usulan — Release

Prasyarat langsung — [25](25-lingkungan.md), [02](02-perangkat.md)

## Tujuan dan kondisi awal

Hasilkan AAB dan APK internal bertanda tangan. Uji pemasangan dan pembaruan pada perangkat RAM 3 GB.

Lihat [spesifikasi pilot](../spec.md).

Script utama hanya membuat APK ARM64 dan tidak meneruskan dua opsi perangkat. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/scripts/build_release.sh](../../../mobile/scripts/build_release.sh)

## Ruang lingkup dan kontrak

Teruskan konfigurasi login dan penggantian sesuai lingkungan, hasilkan AAB dan APK bertanda tangan tanpa menerbitkan. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q3 — Siapkan AAB untuk Google Play Store dan APK bertanda tangan untuk pengujian internal.
- Q29 — Uji internal lalu pilot tertutup, kemudian perluas 5%, 20%, 50%, 100%. Hentikan perluasan bila crash meningkat, bukti hilang atau ada masalah autentikasi dan absensi. Sediakan penonaktifan fitur dari server dengan kontrol keamanan tetap berlaku.

## Uji dan kriteria penerimaan

- [ ] Pasang APK lalu perbarui dari versi didukung pada RAM 3 GB. Periksa ID, nomor build, tanda tangan dan login pada kedua artefak.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Tolak URL produksi non-HTTPS dan kunci kosong. Jangan cetak rahasia. Simpan artefak kompatibel sebelumnya.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum perubahan · Tidak ada endpoint baru. Skrip rilis menyiapkan APK internal universal dan AAB memakai satu konfigurasi dan nomor build. Kandidat di build/release-candidates/<lingkungan>/<versi>+<build>/ beserta metadata, hash dan sertifikat publik. APK universal tidak memakai offset ABI dari APK split lama. Bandingkan versionCode aktual APK lama sebelum uji pembaruan. Pengguna menyetujui uji sintetis dengan kunci sementara terpisah dan URL fiktif tanpa login atau publikasi.

[Bukti build dan batas verifikasi](../verification-01.md).
