# 59 · Terbitkan laporan insiden

Status: needs-triage

Prioritas: P1 · Fase 6 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q88

Prasyarat: [49](49-case.md), [54](54-service.md)

## Tujuan dan kondisi

Layanan Security merekam pemindaian dan transisi SOS dengan riwayat.

**Tujuan** — Klasifikasikan kejadian, kronologi, bukti, tindakan, persetujuan dan revisi.

## Lingkup dan batas

Jaga urutan kejadian dan identitas petugas pada saat kejadian. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Revisi laporan menyimpan versi terdahulu dan catatan investigasi tidak tampil pada portal.
- [ ] Uji pergantian petugas dan keterlambatan pengiriman lintas shift.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Alihkan ke prosedur piket yang disahkan dan pertahankan peristiwa tertunda.

## Titik pemeriksaan dan acuan uji

[app/guard/service.py](<../../../app/guard/service.py>) · [tests/test_guard_notifications.py](<../../../tests/test_guard_notifications.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
