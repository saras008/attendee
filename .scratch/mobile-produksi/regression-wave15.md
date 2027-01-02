# Gelombang 15 · Hasil lokal dan batas pengujian

2 Januari 2027 WIB. Empat agen bekerja paralel. [Matriks](matrix-wave15.csv) memakai definisi [gelombang 14](regression-wave14.md) secara kumulatif. Baris di luar 04, 11, 27, 32, 33, 34, 35 dan 38 mempertahankan klasifikasi sebelumnya. Regresi terarah ini tidak mengulang semua pengukuran gelombang 14. Tiket 28 adalah inventaris.

## Perubahan klasifikasi

- **32** memiliki jalur pengiriman yang dapat dipulihkan pada target staging. [WorkManager](work-wave15.md) melengkapi rekonsiliasi yang diuji sebelumnya. Operator masih perlu menjadwalkan pengiriman untuk peserta yang diizinkan. UAT mencakup reboot, Doze, token kedaluwarsa dan penerimaan pada panel. Integrasi sumber crash mengikuti 11.
- **11** mendapat tes langsung karena [adapter SDK Dart](crash-wave15.md) benar-benar mengirim pesan plugin ke host sintetis. Kode masih parsial sampai jalur native staging, simbol dan penerimaan vendor dapat diintegrasikan setelah persetujuan privasi.
- **27** menjalankan perintah CI pada repositori Git sementara dan menguji dua pemeriksaan persetujuan Bash yang dicocokkan dengan workflow. Berkas biasa yang menggantikan submodul mobile, revisi berbeda, cabang lain, pull request, pekerjaan gagal atau dilewati dan kunci JSON ganda ditolak. Periksa aturan perlindungan environment di GitHub sebelum rilis resmi.
- **33** menjalankan regresi API peran termasuk pemulihan perangkat dengan MFA. Chromium mengisi formulir, memulihkan draf, mengekspor hasil 63 tugas dengan penghambat dan menguji impor dengan pengulangan. Hasil sintetis tidak menggantikan UAT 14 peserta.
- **34 → 04 → 35** masih berupa pengujian pendukung. [Tes lintas tahap](../../tests/test_pilot_handoff.py) memakai UAT, izin dan 14 jendela sintetis. Data sah hanya mencapai review_only. Bukti berubah atau jendela sebelum izin menahan perluasan. Persetujuan, pilot dan perluasan nyata belum berlangsung.
- **38** tetap parsial dengan tes pendukung. [Dua pengukuran HTTP 50 akun](perf-wave15.md) masuk skala pilot tiket 24. Penghentian otomatis dan urutan sampai 10.000 diuji dengan hasil simulasi. Jalankan kembali standar 1.000 akun di host khusus sebelum menaikkan beban.

## Kompatibilitas

Terbitkan ulang izin lama dari pemeriksa 34 memakai register dan bukti yang sah. Gunakan keluaran lengkap tanpa menyunting waktu. Izin approved wajib memuat approved_at dari keputusan pemilik produk dengan zona waktu. Izin hold memakai null. Pemeriksa 04 dan 35 menolak waktu kosong atau di masa depan serta hari yang dimulai sebelum persetujuan. Tanda tangan dan kewenangan tetap harus diverifikasi oleh operator. Tinjau ulang digest bila materi berubah.

Untuk penerbitan bukti CI, GitHub Actions menyediakan GITHUB_SHA dan GITHUB_EVENT_NAME. Hanya push atau workflow_dispatch dari main pada revisi checkout yang sama dapat menghasilkan bukti. Perintah peninjauan offline tetap terpisah.

## Pengulangan

Dari akar repositori jalankan `bash scripts/mobile-regression.sh NAMA` untuk setiap rangkaian. Angka saling tumpang tindih dengan laporan agen. Gunakan database sekali pakai bawaan untuk roles.

| Rangkaian | Hasil lokal |
|---|---|
| unit | 110 tes Python dan 5 + 4 + 1 + 2 tes alat mobile lulus |
| web | 1 Chromium offline dan 34 tes Vitest lulus |
| checks | Kedua pemeriksaan isolasi, 2 tes startup dan 22 tes kontrak serta UAT lulus. 90 deklarasi dan 141 pasangan metode dan rute |
| crash | Analisis bersih dan 7 tes plugin lulus |
| roles | 14 kasus API lulus dalam 181 detik di PostGIS sekali pakai, dengan dua peringatan |
| mobile | 1 kontrak riwayat, 23 tes jurnal staging dan 322 tes aplikasi lulus. Analisis Flutter bersih |

Tidak ada publikasi atau persetujuan baru. Perubahan workflow hanya diverifikasi lokal. DNS, TLS, login 2FA pada domain produksi dan perangkat fisik tidak diuji dalam gelombang ini.

Untuk memeriksa rujukan, persentase dan sidik berkas pilihan, jalankan `.venv/bin/python .scratch/mobile-produksi/audit_wave15.py`. Sidik hanya merekam isi saat audit. Tidak ada pernyataan bahwa seluruh berkas tersebut telah dieksekusi ulang.
