# 79 · Tampilkan risiko SLA

Status: needs-triage

Prioritas: P2 · Fase 7 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q120

Prasyarat: [78](78-sla.md)

## Tujuan dan kondisi

Daftar lokasi mengecek tanggal akhir sedangkan portal juga memeriksa awal kontrak.

**Tujuan** — Pisahkan proyeksi dan aktual disertai asumsi sisa periode.

## Lingkup dan batas

Pertahankan versi efektif sesuai ADR 0033 dan gunakan waktu lokasi. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Ketiadaan dasar proyeksi tidak mengubah nilai historis atau menghasilkan penalti.
- [ ] Uji kontrak mendatang, kontrak berakhir dan amandemen tengah periode.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan penerbitan versi baru dan tampilkan ketentuan sah sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/site_clients/service.py](<../../../app/site_clients/service.py>) · [tests/test_site_clients_api.py](<../../../tests/test_site_clients_api.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
