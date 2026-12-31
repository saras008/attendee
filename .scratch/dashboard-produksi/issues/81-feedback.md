# 81 · Sediakan pengaduan dan evaluasi mandiri

Status: needs-triage

Prioritas: P1 · Fase 7 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q133-134

Prasyarat: [73](73-portal.md), [77](77-complaint.md)

## Tujuan dan kondisi

Portal umum hanya baca dan menggunakan batas kontrak aktif. Driver memiliki alur khusus.

**Tujuan** — Batasi lampiran dan tampilkan progres, tanggapan serta jumlah responden.

## Lingkup dan batas

Ikuti ADR 0005, 0026 dan 0034. Hindari akses langsung ke bukti kehadiran. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] PIC tidak dapat mengubah tiket kontrak lain dan nilai rendah tidak menghasilkan sanksi.
- [ ] Uji dua klien satu lokasi dan akses setelah kontrak berakhir.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tutup kemampuan baru dengan mempertahankan pembatasan akses dan riwayat.

## Titik pemeriksaan dan acuan uji

[app/client_portal/service.py](<../../../app/client_portal/service.py>) · [tests/test_client_portal.py](<../../../tests/test_client_portal.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
