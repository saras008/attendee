# 03 · Tambahkan profil kewenangan baru

Status: ready-for-human

Prioritas: P1 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q66-68

Prasyarat: [02](02-scope.md)

## Tujuan dan kondisi

Backend mengelola beberapa pemberian peran. RLS belum menjadi batas aktif yang terverifikasi.

**Tujuan** — Validasi matriks Direktur, Finance, Manajer Operasional dan Koordinator Wilayah sebelum aktivasi.

## Lingkup dan batas

Pertahankan pemeriksaan server pada setiap organisasi, lokasi dan tindakan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Profil tanpa izin ekspor melihat angka agregat tetapi unduh ditolak dan perubahan akses terlihat di pratinjau.
- [ ] Uji lintas organisasi, dua peran berbeda dan pencabutan akses saat sesi aktif.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan pemberian baru, pulihkan kebijakan terakhir yang sah dan periksa audit.

## Titik pemeriksaan dan acuan uji

[app/phase6/services.py](<../../../app/phase6/services.py>) · [tests/test_phase6_api.py](<../../../tests/test_phase6_api.py>)

## Bukti penyelesaian

[Usulan v1 dan uji awal](../fase-2/matriks-03.md) · [CSV](../fase-2/matriks-03-v1.csv) · [Evaluasi fase](../fase-2/penutupan.md). Belum ada pengesahan atau implementasi profil baru.

## Comments

2026-12-31 · [Evaluasi dan urutan kerja](../fase-2/persiapan.md) · Matriks profil menunggu keputusan pemilik kewenangan.

2026-12-31 · Pengguna memilih menyimpan usulan untuk pemilik kewenangan. Empat nama belum diterima oleh validasi pemberian peran. Simulasi terpisah dari aplikasi. Pertahankan ready-for-human sampai ada keputusan tercatat.
