# 83 · Ganti asumsi hari kerja Billing

Status: ready-for-agent

Prioritas: P0 · Fase 9 · Penagihan resmi

Sumber: [Spesifikasi](../spec.md) Q163-164, Q170

Prasyarat: [69](69-contract.md), [67](67-report.md), [68](68-period.md)

## Tujuan dan kondisi

Billing memperkirakan alpa dari Senin–Jumat dan membentuk jadwal dari hasil kehadiran.

**Tujuan** — Turunkan realisasi dari penugasan, interval dan kontrak efektif termasuk BKO dan koreksi.

## Lingkup dan batas

Ikuti ADR 0035. Tagihan harus bersumber dari kontrak efektif dan realisasi. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Contoh rekonsiliasi

Gunakan kontrak sintetis satu pos Minggu 07.00–19.00. Petugas pertama hadir lima jam, kemudian pos kosong satu jam, lalu BKO pengganti hadir enam jam. Senin OFF. Untuk kontrak berbasis durasi, kontribusi Minggu 11 dari 12 jam dan Senin tidak menghasilkan alpa. Uji juga kontrak bulanan tetap untuk memastikan nilai tidak berubah tanpa aturan penyesuaian yang disetujui.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Shift Minggu sah dihitung, OFF Senin tidak dianggap alpa dan BKO pengganti tidak otomatis ditagihkan.
- [ ] Uji shift Minggu, perubahan tarif tengah periode dan pengiriman ganda tanpa invoice nyata.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan distribusi, rekonsiliasi selisih dan pertahankan versi final sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/billing/service.py](<../../../app/billing/service.py>) · [tests/test_client_portal.py](<../../../tests/test_client_portal.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
