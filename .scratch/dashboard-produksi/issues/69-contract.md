# 69 · Pertahankan kontrak dan tanggal efektif

Status: ready-for-agent

Prioritas: P0 · Fase 7 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q109-113

Prasyarat: [02](02-scope.md)

## Tujuan dan kondisi

Daftar lokasi mengecek tanggal akhir sedangkan portal juga memeriksa awal kontrak.

**Tujuan** — Satukan status aktif, kelompok induk, versi amandemen dan batas data komersial.

## Lingkup dan batas

Pertahankan versi efektif sesuai ADR 0033 dan gunakan waktu lokasi. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Kontrak mendatang belum aktif, perubahan 20 ke 25 per April mempertahankan Maret dan ID kontrak.
- [x] Uji kontrak mendatang, kontrak berakhir dan amandemen tengah periode.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan penerbitan versi baru dan tampilkan ketentuan sah sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/site_clients/service.py](<../../../app/site_clients/service.py>) · [tests/test_site_clients_api.py](<../../../tests/test_site_clients_api.py>) · [app/client_portal/service.py](<../../../app/client_portal/service.py>)

## Bukti penyelesaian

[Bukti parsial untuk temuan P0](../audit-01/verifikasi.md). [Bukti implementasi dan verifikasi lokal](../fase-7/kontrak-69-77.md).

## Comments

2026-12-31 · [Audit 01](../audit-01/hasil.md) · P0. Kontrak mulai 30 hari mendatang sudah dihitung aktif.

2026-12-31 · [Uji ulang 01](../audit-01/verifikasi.md) · Tanggal efektif lokasi dan KPI lulus di empat batas waktu. Amandemen dan riwayat komersial tetap terbuka.
