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

[1.000 permintaan HTTP serentak](../readiness/w7-1000-http.md) · P95 25,31–26,81 detik. Target baca gagal meskipun semua respons berhasil. Rilis tetap ditahan.

[Optimasi Gelombang 8](../readiness/w8-capacity.md) · P95 9,40 dan 4,83 detik untuk 1.000 permintaan serentak. Target satu detik belum terpenuhi.

[Gelombang 9](../readiness/w9-capacity.md) · Uji HTTP sintetis bertingkat dengan empat proses. Target p95 satu detik belum terbukti. Tetap terbuka untuk verifikasi staging.

[Gelombang 10](../readiness/w10-capacity.md) · Profil compact lulus dua putaran hingga 500 serentak di loopback. Target p95 per rute di 1.000 dan verifikasi staging dua host tetap terbuka.

[Gelombang 11](../readiness/w11-capacity.md) · Simulasi HTTPS dua kelompok API lokal. P95 per rute dan validasi pada host staging terpisah tetap terbuka.

[Gelombang 12](../readiness/w12-capacity.md) · Simulasi PostgreSQL native dan HAProxy. Target p95 satu detik dan failover staging bebas galat tetap terbuka.

## Gelombang 13

[Profil kapasitas dua host](../readiness/w13-capacity.md) tersedia. Pengukuran p95 dan failover pada dua host staging masih terbuka.
