# Peta dependensi

Angka tiket tetap mengikuti penomoran awal. F adalah fase pengerjaan, P adalah batas kesiapan. Kolom prasyarat menunjukkan hasil yang diperlukan untuk menutup tiket. Persiapan desain dan uji dapat dilakukan lebih awal. Urutan di bawah valid untuk setiap cabang.

| Tiket | P | F | Prasyarat langsung | Membuka |
|---|---|---|---|---|
| [28 Audit baseline dan cakupan implementasi](issues/28-audit.md) | 0 | 1 | — | [08](issues/08-keamanan.md), [25](issues/25-lingkungan.md), [29](issues/29-privasi.md) |
| [08 Amankan sesi dan data perangkat](issues/08-keamanan.md) | 0 | 2 | [28](issues/28-audit.md) | [02](issues/02-perangkat.md), [03](issues/03-luring.md), [22](issues/22-push.md) |
| [25 Pisahkan lingkungan aplikasi](issues/25-lingkungan.md) | 0 | 2 | [28](issues/28-audit.md) | [01](issues/01-distribusi.md), [02](issues/02-perangkat.md), [11](issues/11-diagnostik.md), [22](issues/22-push.md), [26](issues/26-pemulihan.md) |
| [29 Tutup celah privasi dan validasi biometrik](issues/29-privasi.md) | 0 | 2 | [28](issues/28-audit.md) | [05](issues/05-absensi.md), [11](issues/11-diagnostik.md), [30](issues/30-penerimaan.md), [34](issues/34-izin-pilot.md) |
| [02 Uji akses perangkat selama migrasi](issues/02-perangkat.md) | 0 | 2 | [25](issues/25-lingkungan.md), [08](issues/08-keamanan.md) | [01](issues/01-distribusi.md), [05](issues/05-absensi.md), [20](issues/20-akses.md), [30](issues/30-penerimaan.md) |
| [22 Kirim notifikasi Android melalui FCM](issues/22-push.md) | 1 | 5 | [25](issues/25-lingkungan.md), [08](issues/08-keamanan.md) | [16](issues/16-notifikasi.md) |
| [11 Periksa privasi dan integrasikan Crashlytics](issues/11-diagnostik.md) | 0 | 6 | [25](issues/25-lingkungan.md), [29](issues/29-privasi.md) | [32](issues/32-indikator.md) |
| [01 Siapkan distribusi Android](issues/01-distribusi.md) | 0 | 6 | [25](issues/25-lingkungan.md), [02](issues/02-perangkat.md) | [10](issues/10-pembaruan.md), [37](issues/37-rollback.md) |
| [05 Tangani kegagalan GPS, wajah, jadwal dan pulang](issues/05-absensi.md) | 0 | 3 | [02](issues/02-perangkat.md), [29](issues/29-privasi.md) | [31](issues/31-inti.md) |
| [20 Uji izin administrasi dan pemulihan perangkat](issues/20-akses.md) | 0 | 2 | [02](issues/02-perangkat.md) | [19](issues/19-konfigurasi.md), [23](issues/23-tiket.md), [33](issues/33-uat.md) |
| [30 Lindungi transaksi terkonfirmasi saat pemulihan](issues/30-penerimaan.md) | 0 | 3 | [02](issues/02-perangkat.md), [29](issues/29-privasi.md) | [03](issues/03-luring.md), [26](issues/26-pemulihan.md) |
| [19 Kelola dan simulasikan pengaturan mobile](issues/19-konfigurasi.md) | 1 | 2 | [20](issues/20-akses.md) | [10](issues/10-pembaruan.md), [12](issues/12-monitoring.md), [18](issues/18-identitas.md) |
| [23 Hubungkan laporan petugas ke pusat bantuan](issues/23-tiket.md) | 1 | 5 | [20](issues/20-akses.md) | [13](issues/13-bantuan.md) |
| [03 Uji pekerjaan saat koneksi terputus](issues/03-luring.md) | 0 | 3 | [30](issues/30-penerimaan.md), [08](issues/08-keamanan.md) | [07](issues/07-sos.md), [09](issues/09-performa.md), [31](issues/31-inti.md), [32](issues/32-indikator.md) |
| [26 Uji pemulihan database dan bukti](issues/26-pemulihan.md) | 0 | 7 | [30](issues/30-penerimaan.md), [25](issues/25-lingkungan.md) | [33](issues/33-uat.md) |
| [10 Kendalikan versi dan peluncuran bertahap](issues/10-pembaruan.md) | 1 | 6 | [01](issues/01-distribusi.md), [19](issues/19-konfigurasi.md) | [27](issues/27-rilis.md) |
| [13 Sediakan pelaporan masalah oleh petugas](issues/13-bantuan.md) | 1 | 5 | [23](issues/23-tiket.md) | [35](issues/35-perluasan.md) |
| [31 Verifikasi jadwal, absensi dan bukti inti](issues/31-inti.md) | 0 | 4 | [03](issues/03-luring.md), [05](issues/05-absensi.md) | [06](issues/06-navigasi.md), [07](issues/07-sos.md), [09](issues/09-performa.md), [14](issues/14-absensi-pribadi.md), [24](issues/24-beban.md), [36](issues/36-peran.md), [37](issues/37-rollback.md) |
| [32 Ukur indikator pilot dan latih eskalasi](issues/32-indikator.md) | 0 | 6 | [11](issues/11-diagnostik.md), [03](issues/03-luring.md) | [12](issues/12-monitoring.md), [24](issues/24-beban.md), [37](issues/37-rollback.md) |
| [06 Sesuaikan navigasi dan pesan pemulihan dengan tugas](issues/06-navigasi.md) | 1 | 4 | [31](issues/31-inti.md) | [15](issues/15-aktivitas.md), [16](issues/16-notifikasi.md), [17](issues/17-panduan.md), [18](issues/18-identitas.md) |
| [07 Bedakan penerimaan SOS dan sediakan panggilan lokasi](issues/07-sos.md) | 0 | 5 | [03](issues/03-luring.md), [31](issues/31-inti.md) | [36](issues/36-peran.md) |
| [09 Uji GPS, baterai, foto dan ruang penyimpanan](issues/09-performa.md) | 1 | 4 | [03](issues/03-luring.md), [31](issues/31-inti.md) | [35](issues/35-perluasan.md), [39](issues/39-penyempurnaan.md) |
| [14 Sederhanakan absensi, bukti dan kalender](issues/14-absensi-pribadi.md) | 1 | 4 | [31](issues/31-inti.md) | [35](issues/35-perluasan.md) |
| [12 Pantau kesehatan aplikasi per organisasi](issues/12-monitoring.md) | 1 | 6 | [32](issues/32-indikator.md), [19](issues/19-konfigurasi.md) | [21](issues/21-peringatan.md) |
| [24 Ukur kapasitas dan isolasi pekerjaan berat](issues/24-beban.md) | 0 | 7 | [31](issues/31-inti.md), [32](issues/32-indikator.md) | [33](issues/33-uat.md), [38](issues/38-skala.md) |
| [37 Latih rilis dan rollback lintas versi](issues/37-rollback.md) | 0 | 7 | [01](issues/01-distribusi.md), [31](issues/31-inti.md), [32](issues/32-indikator.md) | [27](issues/27-rilis.md), [33](issues/33-uat.md) |
| [16 Satukan notifikasi dan periksa akses tujuan](issues/16-notifikasi.md) | 1 | 5 | [22](issues/22-push.md), [06](issues/06-navigasi.md) | [35](issues/35-perluasan.md) |
| [17 Sediakan panduan pertama dan bantuan ulang](issues/17-panduan.md) | 1 | 5 | [06](issues/06-navigasi.md) | [35](issues/35-perluasan.md) |
| [18 Terapkan identitas organisasi dan kontak lokasi](issues/18-identitas.md) | 2 | 5 | [19](issues/19-konfigurasi.md), [06](issues/06-navigasi.md) | [39](issues/39-penyempurnaan.md) |
| [36 Verifikasi tugas inti lima peran](issues/36-peran.md) | 0 | 5 | [31](issues/31-inti.md), [07](issues/07-sos.md) | [15](issues/15-aktivitas.md), [33](issues/33-uat.md) |
| [21 Pantau insiden dan antrean perangkat](issues/21-peringatan.md) | 1 | 6 | [12](issues/12-monitoring.md) | [35](issues/35-perluasan.md) |
| [27 Otomatiskan pemeriksaan rilis dan uji rollback](issues/27-rilis.md) | 1 | 7 | [37](issues/37-rollback.md), [10](issues/10-pembaruan.md) | [35](issues/35-perluasan.md), [38](issues/38-skala.md) |
| [39 Sempurnakan tema dan evaluasi iOS](issues/39-penyempurnaan.md) | 2 | 5 | [09](issues/09-performa.md), [18](issues/18-identitas.md) | — |
| [15 Sesuaikan aktivitas dengan penugasan](issues/15-aktivitas.md) | 1 | 5 | [06](issues/06-navigasi.md), [36](issues/36-peran.md) | [35](issues/35-perluasan.md) |
| [33 Jalankan regresi kritis dan UAT staging](issues/33-uat.md) | 0 | 7 | [24](issues/24-beban.md), [26](issues/26-pemulihan.md), [36](issues/36-peran.md), [37](issues/37-rollback.md), [20](issues/20-akses.md) | [34](issues/34-izin-pilot.md) |
| [38 Ukur kapasitas perluasan dan isolasi worker](issues/38-skala.md) | 1 | 7 | [24](issues/24-beban.md), [27](issues/27-rilis.md) | [35](issues/35-perluasan.md) |
| [34 Putuskan kesiapan memulai pilot](issues/34-izin-pilot.md) | 0 | 7 | [33](issues/33-uat.md), [29](issues/29-privasi.md) | [04](issues/04-pilot.md) |
| [04 Ukur hasil pilot lapangan](issues/04-pilot.md) | 0 | 8 | [34](issues/34-izin-pilot.md) | [35](issues/35-perluasan.md) |
| [35 Putuskan perluasan produksi bertahap](issues/35-perluasan.md) | 1 | 8 | [04](issues/04-pilot.md), [09](issues/09-performa.md), [13](issues/13-bantuan.md), [14](issues/14-absensi-pribadi.md), [15](issues/15-aktivitas.md), [16](issues/16-notifikasi.md), [17](issues/17-panduan.md), [21](issues/21-peringatan.md), [27](issues/27-rilis.md), [38](issues/38-skala.md) | — |

## Jalur keputusan

- Mulai dengan 28. Lanjutkan jalur keamanan 08 dan penilaian privasi 29. Persiapan staging 25 dapat berjalan setelah audit.
- Jalur data 02 → 30 → 03 memasok pengujian alur petugas. Pemulihan 26 memerlukan 30 dan staging terisolasi.
- UAT 33 menggabungkan otorisasi, beban, pemulihan, peran dan rollback. Persetujuan 34 membuka pilot 04.
- Perluasan 35 menunggu 04 dan seluruh cabang P1. P2 tidak menghambat pilot.

## Cakupan keputusan

| Keputusan | Tiket |
|---|---|
| Q1 | [06](issues/06-navigasi.md), [31](issues/31-inti.md), [36](issues/36-peran.md) |
| Q2 | [39](issues/39-penyempurnaan.md) |
| Q3 | [01](issues/01-distribusi.md) |
| Q4 | [03](issues/03-luring.md) |
| Q5 | [02](issues/02-perangkat.md) |
| Q6 | [04](issues/04-pilot.md) |
| Q7 | [28](issues/28-audit.md) |
| Q8 | [05](issues/05-absensi.md) |
| Q9 | [05](issues/05-absensi.md), [29](issues/29-privasi.md) |
| Q10 | [05](issues/05-absensi.md) |
| Q11 | [05](issues/05-absensi.md) |
| Q12 | [03](issues/03-luring.md), [30](issues/30-penerimaan.md) |
| Q13 | [03](issues/03-luring.md), [05](issues/05-absensi.md) |
| Q14 | [03](issues/03-luring.md) |
| Q15 | [06](issues/06-navigasi.md) |
| Q16 | [06](issues/06-navigasi.md) |
| Q17 | [07](issues/07-sos.md) |
| Q18 | [04](issues/04-pilot.md), [32](issues/32-indikator.md), [35](issues/35-perluasan.md) |
| Q19 | [02](issues/02-perangkat.md), [08](issues/08-keamanan.md) |
| Q20 | [08](issues/08-keamanan.md) |
| Q21 | [08](issues/08-keamanan.md), [29](issues/29-privasi.md) |
| Q22 | [09](issues/09-performa.md) |
| Q23 | [09](issues/09-performa.md) |
| Q24 | [09](issues/09-performa.md) |
| Q25 | [03](issues/03-luring.md) |
| Q26 | [03](issues/03-luring.md) |
| Q27 | [09](issues/09-performa.md) |
| Q28 | [10](issues/10-pembaruan.md) |
| Q29 | [01](issues/01-distribusi.md), [10](issues/10-pembaruan.md), [35](issues/35-perluasan.md) |
| Q30 | [11](issues/11-diagnostik.md) |
| Q31 | [12](issues/12-monitoring.md), [32](issues/32-indikator.md) |
| Q32 | [13](issues/13-bantuan.md) |
| Q33 | [06](issues/06-navigasi.md), [39](issues/39-penyempurnaan.md) |
| Q34 | [06](issues/06-navigasi.md), [31](issues/31-inti.md) |
| Q35 | [06](issues/06-navigasi.md) |
| Q36 | [06](issues/06-navigasi.md) |
| Q37 | [14](issues/14-absensi-pribadi.md), [31](issues/31-inti.md) |
| Q38 | [14](issues/14-absensi-pribadi.md), [31](issues/31-inti.md) |
| Q39 | [14](issues/14-absensi-pribadi.md) |
| Q40 | [15](issues/15-aktivitas.md), [36](issues/36-peran.md) |
| Q41 | [15](issues/15-aktivitas.md), [36](issues/36-peran.md) |
| Q42 | [15](issues/15-aktivitas.md), [36](issues/36-peran.md) |
| Q43 | [15](issues/15-aktivitas.md), [36](issues/36-peran.md) |
| Q44 | [15](issues/15-aktivitas.md), [36](issues/36-peran.md) |
| Q45 | [16](issues/16-notifikasi.md) |
| Q46 | [17](issues/17-panduan.md) |
| Q47 | [03](issues/03-luring.md) |
| Q48 | [18](issues/18-identitas.md), [39](issues/39-penyempurnaan.md) |
| Q49 | [19](issues/19-konfigurasi.md) |
| Q50 | [19](issues/19-konfigurasi.md) |
| Q51 | [19](issues/19-konfigurasi.md) |
| Q52 | [19](issues/19-konfigurasi.md) |
| Q53 | [20](issues/20-akses.md) |
| Q54 | [02](issues/02-perangkat.md), [20](issues/20-akses.md) |
| Q55 | [20](issues/20-akses.md) |
| Q56 | [07](issues/07-sos.md), [12](issues/12-monitoring.md), [32](issues/32-indikator.md) |
| Q57 | [21](issues/21-peringatan.md), [32](issues/32-indikator.md) |
| Q58 | [12](issues/12-monitoring.md), [21](issues/21-peringatan.md) |
| Q59 | [22](issues/22-push.md) |
| Q60 | [23](issues/23-tiket.md) |
| Q61 | [24](issues/24-beban.md), [38](issues/38-skala.md) |
| Q62 | [24](issues/24-beban.md), [38](issues/38-skala.md) |
| Q63 | [25](issues/25-lingkungan.md) |
| Q64 | [26](issues/26-pemulihan.md) |
| Q65 | [27](issues/27-rilis.md), [37](issues/37-rollback.md) |
| Q66 | [34](issues/34-izin-pilot.md) |
| Q67 | [28](issues/28-audit.md) |
| Q68 | [28](issues/28-audit.md), [39](issues/39-penyempurnaan.md) |
| Q69 | [09](issues/09-performa.md), [31](issues/31-inti.md), [33](issues/33-uat.md) |
| Q70 | [33](issues/33-uat.md) |
| Q71 | [27](issues/27-rilis.md), [33](issues/33-uat.md), [37](issues/37-rollback.md) |
| Q72 | [33](issues/33-uat.md) |
| Q73 | [29](issues/29-privasi.md), [34](issues/34-izin-pilot.md) |
| Q74 | [26](issues/26-pemulihan.md), [30](issues/30-penerimaan.md) |
| Q75 | [04](issues/04-pilot.md), [21](issues/21-peringatan.md), [32](issues/32-indikator.md), [34](issues/34-izin-pilot.md), [35](issues/35-perluasan.md) |
| Q76 | [04](issues/04-pilot.md) |
| Q77 | [04](issues/04-pilot.md), [05](issues/05-absensi.md), [34](issues/34-izin-pilot.md) |
| Q78 | [34](issues/34-izin-pilot.md), [35](issues/35-perluasan.md) |
| Q79 | [28](issues/28-audit.md) |
| Q80 | [27](issues/27-rilis.md), [28](issues/28-audit.md) |
| Q81 | [28](issues/28-audit.md) |
