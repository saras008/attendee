# Roadmap Android

P0 melindungi alur inti sebelum pilot. Tiket 04 menjalankan pilot setelah keputusan 34. P1 melengkapi kemampuan sebelum distribusi massal melalui 35. P2 menyusul setelah stabilisasi. Selesaikan bagian P0 tiap fase tanpa menunggu P1/P2 yang independen.

| Fase | P0 | P1 | P2 | Bukti keluar |
|---|---|---|---|---|
| 1 Audit dan baseline | [28](issues/28-audit.md) | — | — | Inventaris Q1–81 dengan bukti kode, kesenjangan dan kandidat tes. |
| 2 Backend dan keamanan | [02](issues/02-perangkat.md), [08](issues/08-keamanan.md), [20](issues/20-akses.md), [25](issues/25-lingkungan.md), [29](issues/29-privasi.md) | [19](issues/19-konfigurasi.md) | — | Sesi terisolasi, perangkat terverifikasi dan kontrol privasi diuji. |
| 3 Absensi dan luring | [03](issues/03-luring.md), [05](issues/05-absensi.md), [30](issues/30-penerimaan.md) | — | — | Bukti dan antrean pulih tanpa transaksi ganda. |
| 4 Antarmuka mobile | [31](issues/31-inti.md) | [06](issues/06-navigasi.md), [09](issues/09-performa.md), [14](issues/14-absensi-pribadi.md) | — | Alur pribadi lulus pada perangkat fisik termasuk shift malam. |
| 5 Operasi per layanan | [07](issues/07-sos.md), [36](issues/36-peran.md) | [13](issues/13-bantuan.md), [15](issues/15-aktivitas.md), [16](issues/16-notifikasi.md), [17](issues/17-panduan.md), [22](issues/22-push.md), [23](issues/23-tiket.md) | [18](issues/18-identitas.md), [39](issues/39-penyempurnaan.md) | Tugas tiap peran dan SOS lulus dalam kondisi terganggu. |
| 6 Monitoring dan distribusi | [01](issues/01-distribusi.md), [11](issues/11-diagnostik.md), [32](issues/32-indikator.md) | [10](issues/10-pembaruan.md), [12](issues/12-monitoring.md), [21](issues/21-peringatan.md) | — | Artefak bertanda tangan dapat ditelusuri ke versi dan laporan stabilitas. |
| 7 QA dan staging | [24](issues/24-beban.md), [26](issues/26-pemulihan.md), [33](issues/33-uat.md), [34](issues/34-izin-pilot.md), [37](issues/37-rollback.md) | [27](issues/27-rilis.md), [38](issues/38-skala.md) | — | UAT, kapasitas, pemulihan dan rollback disahkan untuk tahap tujuan. |
| 8 Pilot dan peluncuran | [04](issues/04-pilot.md) | [35](issues/35-perluasan.md) | — | Evaluasi hasil pilot, persetujuan dan keputusan per tahap perluasan dicatat. |

## Batas rilis

- Pilot memerlukan login, pemulihan, privasi, jadwal, GPS, wajah, absensi, bukti, antrean, SOS, tugas inti, pengukuran, distribusi dan pemulihan. Hubungi HR dan bantuan lokasi melalui saluran pilot yang disahkan.
- Sebelum peluncuran massal, lengkapi navigasi, kalender, notifikasi, pusat bantuan, versi minimum, monitoring admin, konfigurasi organisasi, optimasi dan otomatisasi.
- Sesudah stabilisasi, lanjutkan branding lengkap, mode gelap lanjutan, tren kesehatan dan optimasi kapasitas di atas kebutuhan rilis. Dukungan iOS memerlukan keputusan tersendiri.
- [Dependensi](dependency-map.md) menentukan urutan. [Progres](progress.md) mencatat apa yang sudah terbukti.
