# Pantau insiden dan antrean perangkat

Status: needs-triage

P1 · Fase 6 · Penanggung jawab usulan — SRE + API

Prasyarat langsung — [12](12-monitoring.md)

## Tujuan dan kondisi awal

Ikuti butir 56–58 dalam [spesifikasi](../spec.md).

Ambang Q57 perlu dihubungkan dengan data 12. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [docs/adr/0029-pembaruan-ringkasan.md](../../../docs/adr/0029-pembaruan-ringkasan.md)

## Ruang lingkup dan kontrak

Kelompokkan insiden per organisasi, layanan dan lokasi. Kirim permintaan retry berizin dengan ID dan status penerimaan. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q57 — Peringatan kritis untuk layanan absensi mati, indikasi akses lintas organisasi tanpa izin, bukti hilang terkonfirmasi atau kegagalan teknis >5% dari minimal 20 transaksi dalam 10 menit. Prioritas tinggi untuk antrean dilaporkan tertunda >1 jam, penyimpanan server >80% dan sertifikat mendekati kedaluwarsa. Versi lama bersifat informasi. Pisahkan penolakan bisnis dan gabungkan peringatan sejenis.
- Q58 — Batasi pemantauan antrean pada jumlah, jenis, usia tertua, percobaan terakhir, kategori kesalahan, kontak terakhir dan penyelesaian. Admin boleh meminta percobaan ulang saat terhubung tanpa menghapus antrean atau mengesahkan penerimaan.
- Q75 — Terapkan klasifikasi SEV-1 hingga SEV-4 dan waktu respons di [register risiko](../risk-register.md). Tidak boleh ada SEV-1/2 terbuka saat peluncuran massal.

## Uji dan kriteria penerimaan

- [ ] Uji 1/20 dan 2/20 gagal teknis dalam 10 menit, penolakan bisnis, notifikasi duplikat, perangkat offline dan pulih.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan tandai selesai saat permintaan baru dikirim. Nonaktifkan aturan bising dengan pemantauan manual pengganti.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · Tambah laporan jumlah dan waktu antrean absensi pada ikatan aktif melalui POST /devices/queue-report, terbatas sesi mobile dan ikatan yang sama. Tambah incidents pada sumber monitoring 12 dan POST /admin/mobile-config/health/{organization_id}/retry/{ticket} dengan ID laporan acak, akses admin terotorisasi dan audit. Permintaan yang sama tetap ber-ID sama sampai perangkat menerima dan melaporkan hasil siklus biasa. Jangan mengubah transaksi, izin atau bukti. Telemetri perangkat bukan jaminan penerimaan server.

[Hasil, cara mengulang dan batas penerimaan](../verification-21.md).

Tambahan Q58 sebelum integrasi akhir · POST queue-report dapat menyertakan last_attempt_age_seconds dan error_category untuk percobaan terakhir di antara absensi yang masih menunggu. Kategori dibatasi ke timeout, storage, receipt dan other. Jangan kirim pesan kesalahan asli. Laporan lama tanpa dua bidang tetap diterima. Distribusikan API lebih dahulu. Waktu dihitung server dari usia yang dilaporkan, panel menandainya sebagai laporan perangkat.

Gelombang 8 sebelum implementasi · GET incidents memakai pemeriksaan lingkup kantor yang sama dengan panel perangkat, termasuk kantor tanpa peringatan. pilot_available false ketika sumber melewati tenggat 30 detik untuk sinyal kritis atau lima menit untuk sumber lainnya. Pertahankan peringatan lokasi sah saat data parsial. Tidak ada perubahan akses, status HTTP atau perintah retry.

Gelombang 11 · Kontrak sebelum perubahan. Tetap gunakan format kelompok insiden. Tambahkan satu kelompok Absensi lintas lokasi bila ambang teknis >5% dari minimal 20 transaksi terpenuhi pada organisasi dan belum tertangkap oleh kelompok kantor. Validasi seluruh lokasi sebelum menampilkan sinyal organisasi. Tanpa notifikasi keluar atau perubahan hak akses.

[Prosedur ekspor dan bukti pengujian gelombang 11](../coding-wave11.md).
