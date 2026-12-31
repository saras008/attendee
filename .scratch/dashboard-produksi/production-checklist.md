# Keputusan kelulusan produksi per gelombang

Salin checklist ini untuk tiap calon rilis. Catat versi, migrasi, organisasi, lokasi, layanan, fitur aktif dan nonaktif, penanggung jawab, tanggal serta lokasi bukti. Status awal **belum disahkan**. Kotak kosong belum membuktikan kelulusan.

## Sebelum pilot

- [ ] Audit 01 selesai dan seluruh P0 terkait beserta prasyaratnya ditutup dengan bukti. Periksa juga 04 untuk uji isolasi, 26 untuk onboarding, 69 untuk kontrak lokasi dan 89 untuk prioritas antrean.
- [ ] Tidak ada kesalahan kritis, masalah isolasi atau masalah keamanan kritis. Uji peran gabungan, akses objek dan pencabutan sesi lulus.
- [ ] Semua jalur bisnis kritis yang aktif lulus termasuk shift malam, bukti, koneksi putus, koreksi, penempatan, jadwal, pengganti dan rekap.
- [ ] Fitur preview dan integrasi di luar lingkup dimatikan atau dibatasi pada UI dan backend. Data contoh tidak menggantikan kegagalan API.
- [ ] Kapasitas tahap rilis dibuktikan dengan hasil pengujian terhadap Q184–Q185. Tidak ada selisih transaksi yang belum dijelaskan.
- [ ] Cadangan, pemulihan database dan objek, audit terpisah, migrasi, kompatibilitas serta rollback terverifikasi dalam latihan.
- [ ] Monitoring dan notifikasi kegagalan teruji. Tim piket memiliki panduan insiden, mode pemeliharaan dan prosedur alternatif absensi serta SOS.
- [ ] [UAT 110](issues/110-uat.md) disetujui untuk lingkup aktif. Pemilik operasional dan teknis menyetujui batas pilot beserta prosedur penghentian.

## Pemeriksaan tambahan sesuai modul

| Modul | Bukti wajib sebelum aktivasi |
|---|---|
| Biometrik | 14 lulus dengan persetujuan privasi dan hasil validasi. Jika mati, buktikan jalur nonbiometrik sah serta onboarding perangkat. |
| Manpower | 54 dan 75 sesuai kontrak. Uji hasil dibanding target dalam satuan setara. |
| Security | 55–57, 59–60 serta 58 bila diwajibkan. Uji eskalasi dan kegagalan kanal. |
| Cleaning | 61–62 dan 63–64 sesuai kontrak. Uji kerja malam dan inspeksi berulang. |
| Driver outsourcing | 65–66 dan 74 serta semua pemeriksaan P0 [panduan Driver](../../docs/driver-rollout.md). Tetap sintetis hingga lulus. Jangan mengasumsikan ada tombol pembatalan peralihan. |
| Portal | 69–73, lalu tiket fitur yang dibuka menurut Q140. Verifikasi dua klien di lokasi sama. |
| Rekap berfoto | 91 dan ADR 0026. Verifikasi izin kontrak, pemisahan persetujuan dan berkas terenkripsi. |
| Payroll nominal | 92–95 dan 112. Slip dan integrasi pembayaran memerlukan 96 dan 97 sesuai fitur. |
| Billing resmi | 83–85 dan 113. Tahan penerbitan bila estimasi hari kerja lama masih digunakan. |

## Sebelum perluasan

- [ ] [Pilot 111](issues/111-pilot.md) diamati minimal 14 hari. Rekonsiliasi dengan prosedur lama selesai dan selisih dijelaskan.
- [ ] Payroll dan billing masing-masing melalui minimal satu siklus paralel bila diaktifkan. Tidak ada pembayaran atau tagihan ganda.
- [ ] Tinjau capaian ketersediaan Q198 dalam jendela yang tepat. Observasi 14 hari tidak membuktikan uptime 30 hari.
- [ ] [Keputusan 114](issues/114-release.md) mencatat lanjut atau tahan, alasan, bukti, pihak yang menyetujui, pemilik rollback dan waktu evaluasi selanjutnya.
- [ ] Setelah aktivasi, periksa transaksi inti, galat, keterlambatan antrean dan kanal piket. Catat hasil per gelombang.

Hentikan perluasan jika ada insiden kritis, akses lintas batas, selisih material yang belum jelas atau kegagalan pemulihan. Isolasi modul terdampak, aktifkan prosedur alternatif, amankan audit dan minta persetujuan ulang setelah perbaikan teruji.
