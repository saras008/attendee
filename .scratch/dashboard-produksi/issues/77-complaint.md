# 77 · Satukan pengaduan lintas layanan

Status: ready-for-agent

Prioritas: P1 · Fase 6 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q107, Q133

Prasyarat: [49](49-case.md), [69](69-contract.md)

## Tujuan dan kondisi

Ringkasan memuat data langsung, antrean dan tren dalam siklus terpisah.

**Tujuan** — Hubungkan tiket dengan kontrak, tindakan, bukti, tanggapan dan verifikasi.

## Lingkup dan batas

Gunakan definisi pemenuhan ADR 0002 dan pembaruan terpisah ADR 0029. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Pembukaan kembali mempertahankan kronologi dan komentar internal tetap tersembunyi.
- [x] Uji satu sumber gagal dan pergantian filter saat permintaan belum selesai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Nonaktifkan tampilan baru dan pertahankan peringatan aktif.

## Titik pemeriksaan dan acuan uji

[app/phase6/dashboard_summary.py](<../../../app/phase6/dashboard_summary.py>) · [tests/test_dashboard_summary_round1.py](<../../../tests/test_dashboard_summary_round1.py>)

## Bukti penyelesaian

[Bukti sintetis, batas dan pemulihan](../fase-6/driver-pengaduan.md) · [Verifikasi kontrak dan pencabutan akses](../fase-7/kontrak-69-77.md)

## Comments
