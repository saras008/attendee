# Tiket 26 — pemulihan database dan bukti

31 Desember 2026 · Pemeriksa teknis Codex · basis 0bab090 dengan perubahan lokal.
[Tiket 26](issues/26-pemulihan.md) · [Hasil JSON tersanitasi](verification-26.json) · [Prosedur](../../docs/BACKUP_RESTORE_RUNBOOK.md)

**T20 lulus pada satu simulasi lokal.** Pengguna menyetujui kontainer terpisah
sebagai bukti sementara. Uji kehilangan host tetap terbuka.

| Ukuran | Target | Hasil |
| --- | --- | --- |
| RPO database | ≤ 900 detik | 0,668 detik |
| RTO layanan utama | ≤ 7.200 detik | 31,406 detik |
| Bukti hilang | 0 | 0 dari 1 JPEG sintetis |
| Transaksi ganda | 0 | 0 pada peristiwa, batch, bukti dan SOS yang diuji |
| Rekonsiliasi | Tidak ada selisih | 29 tabel dibandingkan, termasuk tabel kosong |

## Apa yang diukur

Simulasi dimulai pukul 13.52.47,646 UTC, setelah arsip WAL tersedia. Jam
monoton mengukur usia commit transaksi terakhir yang terbukti pulih saat
gangguan dimulai. Tidak ada transaksi terkonfirmasi yang hilang. Nilai RPO
ini bukan batas terburuk interval pencadangan. RTO mencakup pembekuan
tulisan sumber, Pre-Restore, penolakan kandidat lama, pengambilan dan
dekripsi arsip, pembuatan kandidat, pemutaran WAL, verifikasi bukti,
pembuatan replika baru, Redis, pengujian API dan pemeriksaan audit eksternal.

PostGIS 16-3.5 dan Redis 7.4 berjalan pada Docker lokal. Sumber dan replika
awalnya berada dalam satu kontainer. Arsip terenkripsi berada di kontainer
tanpa jaringan. Kandidat dan replika barunya berada dalam kontainer lain.
Redis memakai kontainer tersendiri. Skema berasal dari model dan penanda
revisi uji. Tidak ada pengalihan server aktif.

## Bukti pemulihan

- Backup logis sebelum pengiriman terakhir ditolak karena batch hilang.
  Salinan fisik pg_basebackup dengan satu segmen WAL tambahan memulihkan
  transaksi terakhir sampai titik bernama. Penanda setelah titik itu tidak
  ikut dipulihkan.
- Perbandingan kandidat dengan replika dan sumber terkunci lulus. Audit
  transaksi cocok dengan nomor bukti dan ID peristiwa. Arsip dengan tag
  berubah, berkas hilang dan penggantian berukuran sama ditolak. JPEG hasil
  pemulihan cocok ukuran dan SHA-256 serta lolos pemeriksaan format.
- Pemeriksaan FastAPI melalui TestClient memakai database dan Redis nyata
  dalam simulasi. Kesiapan, login dan pembacaan batch memberi 200. Batch
  tetap pending_review. Kirim ulang SOS identik memberi 201 dengan ID yang
  sama dan penanda duplikat. Perubahan koordinat memberi 409. Hanya satu
  baris SOS tersisa.
- Tujuh tes backup database dan foto lulus dengan dua peringatan deprecasi.
  Satu tes SOS untuk penyiapan simulasi juga lulus. Percobaan awal berhenti
  sebelum pengukuran karena fixture tidak mengisi kolom watermark wajib.
  Setelah perbaikan, simulasi diulang pada lingkungan baru.

## Reproduksi

Dari akar proyek dengan image lokal dan Python proyek jalankan

```sh
scripts/test-isolated.sh tests/test_database_backups.py tests/test_photo_backups.py
scripts/test-isolated.sh --recovery-drill
```

Pastikan kode keluar nol dan T20_RESULT lulus. [Skrip](../../scripts/recovery_drill.py)
hanya untuk fixture sintetis. Bandingkan hash skrip dalam JSON saat meninjau
hasil. Jangan menyimpan dump atau log mentah dalam tiket.

## Batas keputusan

Pengukuran tidak mencakup hilangnya host, pemulihan kunci dari penyimpanan
terpisah, penyedia S3, beban nyata, jalur TLS dan jaringan perangkat,
pengalihan trafik atau pekerja produksi. Uji belum membuktikan rentang
cadangan harian dan WAL kontinu selama operasi normal. Kunci sementara
dan arsip simulasi tidak dipertahankan. DBA dan SRE perlu menjalankan uji
lintas host dengan data sintetis representatif, seluruh objek yang wajib
disimpan serta verifikasi hak akses sesuai [ADR 0027](../../docs/adr/0027-cadangan-foto-operasional.md).
Jadwal pengujian berikutnya paling lambat Januari 2027 dan setelah perubahan
besar. Tidak ada penjadwalan otomatis atau perubahan konfigurasi produksi.

[Pemeriksaan konfigurasi sebelum deployment dan pemulihan](deploy-wave13.md) · Gelombang 13.

[Gelombang 14 · bukti dan batas verifikasi](deploy-wave14.md)
