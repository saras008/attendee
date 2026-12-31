# 86 · Kelola keberatan dan tampilan tagihan

Status: needs-triage

Prioritas: P2 · Fase 7 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q137-138

Prasyarat: [82](82-documents.md), [85](85-invoice.md)

## Tujuan dan kondisi

Portal umum hanya baca dan menggunakan batas kontrak aktif. Driver memiliki alur khusus.

**Tujuan** — Tampilkan dokumen final bagi PIC Finance dan catat nilai, bukti serta batas respons sengketa.

## Lingkup dan batas

Ikuti ADR 0005, 0026 dan 0034. Hindari akses langsung ke bukti kehadiran. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Tagihan draf dan margin internal tersembunyi dan revisi menjaga nomor referensi keberatan.
- [ ] Uji dua klien satu lokasi dan akses setelah kontrak berakhir.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tutup kemampuan baru dengan mempertahankan pembatasan akses dan riwayat.

## Titik pemeriksaan dan acuan uji

[app/client_portal/service.py](<../../../app/client_portal/service.py>) · [tests/test_client_portal.py](<../../../tests/test_client_portal.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
