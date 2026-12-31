# 56 · Verifikasi patroli per putaran

Status: needs-triage

Prioritas: P1 · Fase 6 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q82-84

Prasyarat: [55](55-post.md)

## Tujuan dan kondisi

Layanan Security merekam pemindaian dan transisi SOS dengan riwayat.

**Tujuan** — Bekukan aturan rute, pantau progres dan alasan titik terlewat atau gangguan teknis.

## Lingkup dan batas

Jaga urutan kejadian dan identitas petugas pada saat kejadian. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Pergantian petugas tidak menggandakan checkpoint atau menghilangkan pemindai pertama.
- [ ] Uji pergantian petugas dan keterlambatan pengiriman lintas shift.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Alihkan ke prosedur piket yang disahkan dan pertahankan peristiwa tertunda.

## Titik pemeriksaan dan acuan uji

[app/guard/service.py](<../../../app/guard/service.py>) · [tests/test_guard_notifications.py](<../../../tests/test_guard_notifications.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments

2026-12-31 · [Audit 01](../audit-01/hasil.md) · Daftar rute patroli menyamakan 503 dengan hasil kosong.
