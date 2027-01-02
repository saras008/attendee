# Gelombang 8 · Pengukuran dan rekonsiliasi P0

1 Januari 2027 WIB · Perubahan lokal pada [32](issues/32-indikator.md) dan [04](issues/04-pilot.md). Pengujian sintetis tanpa server produksi, perangkat fisik, SDK eksternal atau data nyata. Tidak ada perubahan API, migrasi, otorisasi, pengiriman data maupun jalur peluncuran aplikasi.

## Yang berubah

- [Alat staging Dart](../../mobile/tool/pilot_staging.dart) membaca jurnal terenkripsi 03. Alat memastikan lingkungan staging dan ikatan pemilik sesi aktif sebelum dan sesudah pembacaan. Daftar UUID pengganti harus cocok satu per satu dengan isi jurnal yang masih tersimpan untuk pemilik tersebut. Waktu kelayakan kirim berasal dari transisi koneksi yang diukur oleh penguji. Waktu percobaan terakhir tidak dipakai sebagai pengganti.
- Untuk jalur diagnostik 11, penghitung lokal memanggil penyaring dengan perekam tiruan yang hanya menghitung sesi Dart. Beberapa sinyal fatal dalam satu sesi dihitung sekali. Sesi tanpa pengukuran tetap masuk penyebut cakupan. Tidak ada ID sesi yang bisa dikaitkan dengan transaksi.
- [Pembanding staging](../../scripts/pilot_staging.py) menolak perbedaan organisasi, periode, lokasi dan build, sumber yang sudah terisi, identitas tambahan, waktu tidak valid, UUID ganda dan hitungan sesi tidak konsisten. UUID organisasi harus berasal dari lingkup berwenang terpisah. Alat ini hanya memeriksa konsistensi sampel yang sudah diotorisasi. Keputusan selalu ditahan meskipun semua angka memenuhi ambang.
- [Evaluator 32](../../app/services/pilot_metrics.py) dan [evaluasi 14 hari](../../app/services/pilot_rollout.py) mengizinkan check-in dan check-out pada ID rekaman absensi yang sama untuk penugasan dan lokasi sama, termasuk shift malam lintas hari. Rekaman yang dipakai ulang untuk penugasan atau lokasi lain, aksi ganda dan tanda terima yang dipakai ulang tetap menahan perluasan.

## Ulangi dari akar proyek

```sh
bash scripts/test-pilot-staging.sh
.venv/bin/python -m unittest tests.test_pilot_staging tests.test_pilot_metrics tests.test_pilot_rollout tests.test_pilot_handoff
.venv/bin/ruff check tests/test_pilot_{staging,metrics,rollout}.py scripts/pilot_staging.py app/services/pilot_{metrics,rollout}.py
(cd mobile && dart analyze tool/pilot_staging.dart test/core/sync/pilot_staging_test.dart)
(cd mobile && flutter test --no-pub -r expanded test/core/sync/pilot_staging_test.dart test/core/sync/recovery_test.dart test/core/error/crash_diagnostics_test.dart)
```

29 tes Python dan 14 tes Flutter lulus. Ruff dan analisis Dart terarah bersih. Dua tes Flutter dari uji kontrak juga termasuk dalam 14 tes. Kasus pulang pada rekaman yang sama semula terhitung satu duplikasi, lalu lulus setelah perbaikan. Uji kontrak menjalankan jurnal Flutter dan mengirimkan berkas sintetis sementara ke evaluator Python lokal. Hasil yang diharapkan tercapai, yaitu 1/1 penerimaan unik dan P95 60 detik dari waktu simulasi, 2/3 sesi terukur, satu sesi fatal, satu bebas crash. Status ditahan karena sesi bebas crash di bawah ambang. Angka waktu simulasi ini tidak mengukur performa infrastruktur.

Untuk memeriksa dua berkas sintetis secara manual gunakan `.venv/bin/python -m scripts.pilot_staging --organization "$ORG" "$SERVER" "$SAMPLE"`. Berkas SERVER mengikuti Export dengan tepat satu kelompok, submissions kosong, jumlah sesi nol serta reported tanpa client maupun diagnostics. Berkas SAMPLE mengikuti StagingSample. Kode keluar 1 untuk laporan staging dan 2 untuk masukan tidak valid. Skrip uji kontrak keluar 0 jika hasil persis sesuai skenario yang diharapkan.

## Batas dan tindak lanjut

Status teknis tetap parsial. Potret jurnal tidak mencakup transaksi daring yang tidak masuk jurnal, transaksi yang terhapus, atau riwayat seluruh pengulangan. Jumlah retry dilaporkan tidak tersedia. Penolakan tanpa data server yang memadai tetap dihitung secara konservatif. Data sesi hanya dari Dart sintetis. Jangan gunakan potret lokal untuk mengesahkan target produksi.

- [11](verification-11.md), [29](verification-29.md), [32](verification-32.md) masih memerlukan tinjauan privasi independen, validasi wajah, SDK dan cakupan pengukuran aktual yang disetujui, ekspor server serta latihan piket.
- [34](verification-34.md), [33](verification-33.md), [36](verification-36.md), [04](verification-04.md) menunggu kandidat staging yang sama, UAT 14 peserta untuk seluruh peran, persetujuan dan observasi lapangan 14 hari.
- [24](verification-24.md), [26](verification-26.md), [37](verification-37.md) tetap memerlukan pengujian kapasitas yang mewakili produksi, pemulihan lintas host dan pemulihan lintas versi. Lihat laporan terpisah bila ada pengukuran baru gelombang 8.
