# 84 · Simulasikan draf tagihan

Status: needs-triage

Prioritas: P1 · Fase 9 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q121, Q161-162, Q165

Prasyarat: [83](83-billbase.md), [78](78-sla.md), [03](03-roles.md)

## Tujuan dan kondisi

Billing memperkirakan alpa dari Senin–Jumat dan membentuk jadwal dari hasil kehadiran.

**Tujuan** — Versikan metode, tarif, pembulatan, tambahan dan penyesuaian SLA sesuai persetujuan Finance.

## Lingkup dan batas

Ikuti ADR 0035. Tagihan harus bersumber dari kontrak efektif dan realisasi. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Satu kejadian tidak mengurangi dua kali dan setiap nominal tertaut ke dasar hitung.
- [ ] Uji shift Minggu, perubahan tarif tengah periode dan pengiriman ganda tanpa invoice nyata.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan distribusi, rekonsiliasi selisih dan pertahankan versi final sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/billing/service.py](<../../../app/billing/service.py>) · [tests/test_client_portal.py](<../../../tests/test_client_portal.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
