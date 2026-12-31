# 72 · Kelola akhir kontrak

Status: needs-triage

Prioritas: P1 · Fase 7 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q114-115, Q130

Prasyarat: [69](69-contract.md), [50](50-notify.md)

## Tujuan dan kondisi

Daftar lokasi mengecek tanggal akhir sedangkan portal juga memeriksa awal kontrak.

**Tujuan** — Jadwalkan pengingat, tinjau personel dan batasi akses masa penyelesaian.

## Lingkup dan batas

Pertahankan versi efektif sesuai ADR 0033 dan gunakan waktu lokasi. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Hari setelah berakhir menolak monitoring langsung dan setelah masa penyelesaian akses lama ditutup.
- [ ] Uji kontrak mendatang, kontrak berakhir dan amandemen tengah periode.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan penerbitan versi baru dan tampilkan ketentuan sah sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/site_clients/service.py](<../../../app/site_clients/service.py>) · [tests/test_site_clients_api.py](<../../../tests/test_site_clients_api.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
