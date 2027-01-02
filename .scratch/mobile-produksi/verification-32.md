# Verifikasi 32 · evaluasi lokal dan latihan eskalasi

Revisi dasar `0bab090` dengan perubahan lokal, Python 3.14.9, pemeriksa otomatis agen indikator32. Hanya data sintetis. Tanpa perangkat, basis data, migrasi, Firebase atau pengiriman pesan.

```sh
.venv/bin/python -m unittest tests.test_pilot_metrics
.venv/bin/python -m scripts.pilot_metrics --demo
.venv/bin/ruff check app/services/pilot_metrics.py scripts/pilot_metrics.py tests/test_pilot_metrics.py
```

11 pengujian lulus dan Ruff bersih. [Sampel dan latihan](../../scripts/pilot_metrics.py) menghasilkan laporan JSON untuk 31 Desember 2026 pukul 10–12 UTC, build 10, satu lokasi sintetis. [Pengujian](../../tests/test_pilot_metrics.py) juga mencakup dua lokasi dengan cakupan berbeda, organisasi salah, konflik penugasan, pemulihan berbeda, batas 5% dan timeout.

- Kondisi awal memenuhi target hitungan. Dari 100 pengajuan valid unik, 99 diterima. Satu belum diterima, 10 pengulangan dan satu penolakan bisnis. Sesi bebas crash 199/200 (99,5%), cakupan 200/201. P95 beranda 3 detik dari 20 sampel, sinkronisasi 60 detik dari satu sampel. Nol konflik, bukti hilang, akses ilegal dan insiden berat terbuka dalam sampel.
- Sumber diagnostik dihilangkan. Hasil `hold` dan `stale_sources` menyebut diagnostics walaupun angka lama tersedia.
- Latihan SIM-32, bukti hilang satu di lokasi sintetis. Hasil `hold` walau pengiriman 99%. SEV-1 terdeteksi 11.40, tenggat 11.55, respons pertama 11.56. Evaluator menandai keterlambatan dan insiden masih terbuka.

## Tindakan manual saat latihan

Tahan perluasan, isolasi data terdampak dan amankan audit. Catat ID, cakupan, waktu serta dampak. Hubungi piket teknis dan keamanan. Pada 11.55 tanpa respons eskalasikan kepada kepala fungsi dan pemilik produk. Rekonsiliasi ulang manifest, penerimaan dan hasil pemulihan. Catat uji ulang, mitigasi, persetujuan melanjutkan dan tindak lanjut sesuai [register risiko](risk-register.md). Simulasi berhenti pada keputusan eskalasi. Belum menghubungi piket atau menguji pemulihan riil.

## Kontrak dan batas

Gunakan `.venv/bin/python -m scripts.pilot_metrics --organization UUID berkas.json` hanya untuk ekspor tepercaya yang sudah diotorisasi dan dibatasi server. UUID berfungsi untuk memeriksa lingkup. Kode keluar 0 untuk target tercapai, 1 untuk tahan dan 2 untuk masukan tidak valid. Demo mengembalikan 0 bila latihan berjalan. [Skema Export](../../app/services/pilot_metrics.py) dan fungsi synthetic mendefinisikan masukan. Satu perangkat aktif dihitung sekali pada kombinasi build dan lokasi terakhir. Gunakan UUID acak pengganti konsisten untuk rekonsiliasi. Sesi hanya berupa jumlah agregat. Jangan sertakan identitas, foto atau log mentah.

Sumber harus melaporkan hasil pemeriksaan manifest dan pemulihan, lima jenis uji isolasi dua organisasi, status sertifikat dan versi, serta tenggat hari kerja yang disahkan untuk SEV-3/4. Isi eligible_sync saat jaringan kembali dalam kondisi aktif untuk transaksi layak kirim tanpa waktu tinjauan manusia. Batas kesegaran sementara mengikuti Q56 sejak akhir periode, 30 detik untuk sumber kritis dan 300 detik untuk lainnya. Laporan historis tidak membuktikan kondisi terkini.

Masih perlu ekspor langsung dari 03 dan 11, validasi cakupan pilot nyata, uji isolasi aktual dan latihan piket terotorisasi. Tampilan web, SOS dan pengiriman notifikasi ditangani terpisah. Hasil sintetis tidak memberikan izin rilis.

[Gelombang 12 · Riwayat foreground, penerimaan PostGIS dan agregat diagnostik](feed-wave12.md) diuji secara lokal.

[Gelombang 13 · Jurnal staging lintas sesi dengan penyimpanan terenkripsi](monitor-wave13.md).

[Implementasi dan batas uji gelombang 13](monitor-wave13.md)

[Gelombang 14 · Jalur otomatis staging dan pengujian panel](monitor-wave14.md)
