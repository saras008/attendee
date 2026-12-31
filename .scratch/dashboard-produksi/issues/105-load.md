# 105 · Perluas uji beban dan lonjakan

Status: ready-for-agent

Prioritas: P0 · Fase 10 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q3, Q174, Q184-185

Prasyarat: [88](88-env.md), [101](101-metrics.md), [34](34-sync.md)

## Tujuan dan kondisi

Probe tersedia untuk pembacaan. Lonjakan transaksi belum dibuktikan.

**Tujuan** — Uji penulisan absensi, foto, luring, portal, dashboard dan ekspor pada profil fase yang diaktifkan.

## Lingkup dan batas

Gunakan staging terisolasi dan akun sintetis khusus. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Laporan mencantumkan p95, kegagalan dan hitungan unik sebelum serta sesudah lonjakan.
- [x] Ukur beberapa siklus dengan gangguan satu dependensi dan bandingkan jumlah unik.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan generator beban dan pulihkan konfigurasi staging sebelumnya.

## Titik pemeriksaan dan acuan uji

[scripts/load_test.py](<../../../scripts/load_test.py>) · [docs/PERFORMANCE_TESTING.md](<../../../docs/PERFORMANCE_TESTING.md>)

## Bukti penyelesaian

[Bukti lokal](../readiness/101-105-109.md)

## Comments

31 Desember 2026 UTC · Target p95 belum tercapai. [Hasil dan batas uji](../readiness/101-105-109.md). Aktivasi ditahan.

Gelombang 7 · [Hasil pengujian campuran](../readiness/w7-105-106.md). P95 lokal lulus untuk 20 siklus. Verifikasi staging dan persetujuan operasi masih diperlukan.
