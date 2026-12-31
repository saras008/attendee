# 73 · Buka portal agregat bertahap

Status: needs-triage

Prioritas: P1 · Fase 7 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q122-126, Q140

Prasyarat: [70](70-pic.md), [71](71-flags.md), [72](72-renew.md)

## Tujuan dan kondisi

Portal umum hanya baca dan menggunakan batas kontrak aktif. Driver memiliki alur khusus.

**Tujuan** — Uji indikator per layanan, kontrak dan tanggal, batasi identitas, ekspor serta bukti.

## Lingkup dan batas

Ikuti ADR 0005, 0026 dan 0034. Hindari akses langsung ke bukti kehadiran. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Dua klien pada lokasi sama hanya melihat agregat masing-masing tanpa akses foto langsung.
- [ ] Uji dua klien satu lokasi dan akses setelah kontrak berakhir.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tutup kemampuan baru dengan mempertahankan pembatasan akses dan riwayat.

## Titik pemeriksaan dan acuan uji

[app/client_portal/service.py](<../../../app/client_portal/service.py>) · [tests/test_client_portal.py](<../../../tests/test_client_portal.py>) · [frontend/src/app/(portal)/client-portal/page.tsx](<../../../frontend/src/app/(portal)/client-portal/page.tsx>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
