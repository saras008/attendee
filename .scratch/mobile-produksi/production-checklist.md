# Checklist keputusan produksi

**Keputusan saat ini — [tahan pilot](verification-34.md).** Kotak hanya dicentang dengan bukti untuk build yang sama. Catat alasan penundaan dan penanggung jawab di [progres](progress.md).

## A · Sebelum pilot — tiket 34

- [ ] Audit baseline selesai. Pastikan pembatas registrasi dan penggantian di produksi ditangani lewat desain aktivasi terbatas yang telah diuji. Verifikasi login lama dan migrasi sesuai ADR 0012.
- [ ] Persetujuan privasi, keamanan dan operasional tersedia. Validasi wajah, keaktifan, siklus retensi dan penghapusan seluruh kelas Q73 lulus. Ikuti [hardening](../../docs/PRODUCTION_HARDENING.md). Jangan aktifkan biometrik sebelumnya.
- [ ] Staging terpisah. Paket Android, Firebase, API, storage dan database telah diverifikasi. APK dan AAB bertanda tangan lolos pengujian serta pemeriksaan konfigurasi.
- [ ] Lengkapi [pemeriksaan deployment](../../docs/PRODUCTION_DEPLOYMENT.md) mencakup HTTPS, firewall, jam server, cookie, port internal, akun admin, rahasia dan pemantauan.
- [ ] Buktikan cadangan database penuh harian, perlindungan perubahan, backup bukti terenkripsi di luar host, retensi dan alarm usia cadangan. [Simulasi pemulihan](../../docs/BACKUP_RESTORE_RUNBOOK.md) lulus di lingkungan terisolasi. Jadwalkan setiap bulan dan setelah perubahan penyimpanan atau migrasi.
- [ ] T01–T20 dan R1–R6 lulus. UAT 14 peserta memenuhi Q72. Uji kelas RAM 3 GB, beban pilot, jaringan buruk, pengingat, SOS dan rollback selesai.
- [ ] Telemetri telah ditinjau, indikator Q18 terukur dan petugas piket memahami eskalasi. Catat kontak HR, supervisor, bantuan dan darurat di tempat berakses terbatas.
- [ ] Catat persetujuan mulai, organisasi dan lokasi, peserta, versi, masa observasi, saluran fallback dan batas penghentian. Baru setelah itu jalankan 04.

## B · Sebelum distribusi massal — tiket 35

- [ ] Hasil 14 hari memenuhi [kriteria](acceptance-criteria.md). Tidak ada SEV-1/2 terbuka, bukti hilang, transaksi ganda atau pelanggaran isolasi.
- [ ] Semua prasyarat 35 termasuk P1 lulus. Periksa ulang regresi, UAT yang terdampak, build, migrasi dan kapasitas untuk populasi tujuan.
- [ ] Periksa distribusi versi, pengaturan minimum, opsi pemulihan antrean dan pemutusan fitur yang aman.
- [ ] Lengkapi persetujuan berikut. Simpan referensi bukti, waktu dan keputusan tiap fungsi.

| Fungsi | Bukti | Status |
|---|---|---|
| Engineering | Kompatibilitas aplikasi, API dan perbaikan | Menunggu |
| QA | Regresi, UAT dan hasil pilot | Menunggu |
| Infrastruktur | Kapasitas, backup, pemulihan dan monitoring | Menunggu |
| Keamanan dan privasi | Akses, biometrik, retensi dan diagnostik | Menunggu |
| HR | Kebijakan, koreksi dan rekonsiliasi payroll | Menunggu |
| Operasional | Kesiapan lokasi, dukungan dan fallback | Menunggu |
| Pemilik produk | Keputusan akhir beserta batas tahap | Menunggu |

## C · Setiap tahap 5%, 20%, 50%, 100%

- [ ] Catat kohor dan versi. Tinjau indikator Q18, kegagalan autentikasi, antrean, bukti serta kapasitas sebelum menaikkan persentase.
- [ ] Jika crash naik, autentikasi atau absensi terganggu, bukti hilang atau isolasi gagal, hentikan perluasan. Pertahankan kompatibilitas klien yang sudah terpasang.
- [ ] Pulihkan layanan sesuai latihan 37. Jangan menghapus data lokal atau menurunkan skema secara destruktif. Uji ulang dan minta keputusan melanjutkan.
