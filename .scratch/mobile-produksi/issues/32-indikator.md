# Ukur indikator pilot dan latih eskalasi

Status: needs-triage

P0 · Fase 6 · Penanggung jawab usulan — SRE + QA

Prasyarat langsung — [11](11-diagnostik.md), [03](03-luring.md)

## Tujuan dan kondisi awal

Pemantauan cadangan saja belum membuktikan kualitas transaksi. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [scripts/monitor_backup_age.sh](../../../scripts/monitor_backup_age.sh), [docs/PRODUCTION_DEPLOYMENT.md](../../../docs/PRODUCTION_DEPLOYMENT.md)

## Ruang lingkup dan kontrak

Siapkan pengukuran Q18 per build dan lokasi serta jalur eskalasi manual. Rekonsiliasi hitungan klien dengan catatan penerimaan. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q18 — Ukur semua indikator dan ambang pada [kriteria penerimaan](../acceptance-criteria.md).
- Q31 — Tambahkan Monitoring Aplikasi Mobile di web untuk Super Admin dan admin organisasi sesuai lingkup server. Tampilkan perangkat aktif, adopsi versi, sesi bebas crash, keberhasilan absensi, antrean tertunda, kegagalan sinkronisasi, masalah per lokasi dan waktu laporan terakhir.
- Q56 — Tampilkan SOS dalam lima detik sesuai ADR 0029, perbarui masalah kritis tiap 30 detik, statistik operasional tiap lima menit dan tren secara berkala. Tampilkan waktu laporan terakhir.
- Q57 — Peringatan kritis untuk layanan absensi mati, indikasi akses lintas organisasi tanpa izin, bukti hilang terkonfirmasi atau kegagalan teknis >5% dari minimal 20 transaksi dalam 10 menit. Prioritas tinggi untuk antrean dilaporkan tertunda >1 jam, penyimpanan server >80% dan sertifikat mendekati kedaluwarsa. Versi lama bersifat informasi. Pisahkan penolakan bisnis dan gabungkan peringatan sejenis.
- Q75 — Terapkan klasifikasi SEV-1 hingga SEV-4 dan waktu respons di [register risiko](../risk-register.md). Tidak boleh ada SEV-1/2 terbuka saat peluncuran massal.

## Uji dan kriteria penerimaan

- [x] Masukkan sampel sintetis termasuk retry dan penolakan bisnis. Pastikan satu transaksi dihitung sekali dan sumber mati ditandai. Latih respons SEV-1.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan gabungkan identitas dengan crash. Hentikan perluasan bila data tidak cukup.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Verifikasi sintetis dan latihan manual](../verification-32.md) lulus secara lokal. Menunggu sumber pilot dan latihan piket aktual.

## Comments

Kontrak sebelum implementasi · Evaluator lokal berbasis JSON untuk satu organisasi dan periode per berkas. Masukan berupa kelompok build/lokasi tersamarkan, pengajuan, penerimaan, hasil pemeriksaan integritas, agregat sesi tanpa identitas, waktu sumber dan insiden. Tolak kolom tambahan dan data tak konsisten tanpa mencetak isi masukan. Keluaran berbentuk agregat dan daftar peringatan. Tidak mengubah API, otorisasi, skema atau klien. Statistik web dan pengiriman peringatan berlanjut di tiket 12 dan 21.

Gelombang 8 · Kontrak lokal sebelum perubahan. Gunakan jurnal 03 milik sesi terikat dan jumlah sesi Dart sintetis 11 untuk menguji rekonsiliasi 32 per build, lokasi, organisasi dan periode. Hanya UUID pengganti dari pemetaan uji diizinkan pada keluaran antrean. Larang penyertaan identitas, teks kesalahan, payload atau log. Jangan kirim data, ubah API atau aktifkan SDK. Tahan keputusan staging meski target sampel terpenuhi. Bedakan ID catatan absensi yang sama untuk masuk dan pulang dari duplikasi aksi yang sama.

[Gelombang 8 · Rekonsiliasi dengan jurnal Android dan penghitung Dart sintetis](../p0-wave8.md) lulus lokal. Keputusan produksi tetap ditahan.

Gelombang 11 · Kontrak sebelum perubahan. Gabungkan sumber server dan rekap klien yang sebelumnya disahkan operator pada organisasi, jendela dan himpunan lokasi/build yang sama. Pertahankan waktu pengamatan, jangan menyimpulkan jumlah diagnostik ketika sumber tidak tersedia. Publikasi lokal atomik ke format Export yang dibaca panel. Tidak ada pengambilan log mentah, SDK, akses basis data, perubahan API atau persetujuan rilis.

[Prosedur ekspor dan bukti pengujian gelombang 11](../coding-wave11.md).

Gelombang 12 · Kontrak sebelum perubahan. Catat percobaan pengajuan dan retry dalam memori selama runner staging terikat aktif. Alias transaksi berasal dari namespace acak per peserta dan jendela yang diberikan operator. Impor jumlah diagnostik terpisah tanpa identitas sesi, baca catatan penerimaan SQL secara read-only dengan filter tenant, peserta dan lokasi, lalu teruskan ke publikasi atomik 11. Tolak konflik cakupan, sumber dan waktu tanpa menampilkan data. Tidak mengubah API, skema, SDK, autentikasi atau pengiriman data.

[Gelombang 12 · Pengujian sumber dan batas integrasi](../feed-wave12.md).

Gelombang 13 · Kontrak sebelum perubahan. Tambahkan penyimpanan terenkripsi khusus runner staging untuk segmen lintas sesi terikat akun dan perangkat. Hanya riwayat tersamar tersimpan. Tolak riwayat hilang, terputus, tidak sah atau kedaluwarsa. Gabungkan pengulangan di perangkat tanpa pengiriman data, SDK, perubahan skema, atau pengaktifan di aplikasi produksi.

[Gelombang 13 · Penyimpanan staging lintas sesi dan pembersihan](../monitor-wave13.md).

[Gelombang 15](../work-wave15.md) · WorkManager staging dan rekonsiliasi tersedia. Uji Doze dan reboot fisik. Sumber vendor mengikuti 11.
