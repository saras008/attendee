# 106 · Optimalkan query dan cache terukur

Status: ready-for-agent

Prioritas: P1 · Fase 10 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q186-187

Prasyarat: [105](105-load.md)

## Tujuan dan kondisi

Probe tersedia untuk pembacaan. Lonjakan transaksi belum dibuktikan.

**Tujuan** — Bandingkan profil indeks, pool, paginasi dan cache sebelum serta sesudah perubahan.

## Lingkup dan batas

Gunakan staging terisolasi dan akun sintetis khusus. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Beralih organisasi atau mencabut peran tidak mengembalikan cache lama dan p95 diukur ulang.
- [x] Ukur beberapa siklus dengan gangguan satu dependensi dan bandingkan jumlah unik.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan generator beban dan pulihkan konfigurasi staging sebelumnya.

## Titik pemeriksaan dan acuan uji

[scripts/load_test.py](<../../../scripts/load_test.py>) · [docs/PERFORMANCE_TESTING.md](<../../../docs/PERFORMANCE_TESTING.md>)

## Bukti penyelesaian

[Bukti lokal](../readiness/w3-106.md)

## Comments

31 Desember 2026 UTC · [Gelombang 3](../readiness/w3-106.md). Target p95 belum tercapai. Rilis ditahan.

Gelombang 7 · [Hasil pengujian campuran](../readiness/w7-105-106.md). P95 lokal lulus untuk 20 siklus. Verifikasi staging dan persetujuan operasi masih diperlukan.
