# 70 · Pisahkan akun PIC dari karyawan

Status: needs-triage

Prioritas: P1 · Fase 7 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q127-129

Prasyarat: [69](69-contract.md), [06](06-auth.md)

## Tujuan dan kondisi

Portal menghubungkan akun dengan perusahaan. Jalur akun biasa mensyaratkan tautan karyawan.

**Tujuan** — Uji pemberian profil dan delegasi PIC tanpa menambah personel penyedia.

## Lingkup dan batas

Ikuti ADR 0024 dan batas perangkat. Pertahankan faktor kedua yang sudah terdaftar. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] PIC lokasi A tidak dapat membaca lokasi B dan permintaan peran baru menunggu verifikasi admin.
- [ ] Uji sesi kedaluwarsa dan akun dengan peran benar tetapi lingkup salah.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan aktivasi dan pertahankan pemeriksaan identitas yang telah berlaku.

## Titik pemeriksaan dan acuan uji

[app/client_portal/service.py](<../../../app/client_portal/service.py>) · [tests/test_client_portal.py](<../../../tests/test_client_portal.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
