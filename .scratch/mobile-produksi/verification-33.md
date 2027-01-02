# Regresi kritis dan UAT · 33

31 Desember 2026 · pemeriksa Codex · basis API 0bab090, Android 26d28ea dan perubahan lokal. **Belum ada hasil UAT manusia.** Pengujian lokal menggunakan data sintetis. Tidak ada aktivitas di ponsel atau akses ke sistem produksi.

## Cara mengulang

Jalankan dari akar proyek dengan Python proyek, citra PostGIS lokal 16-3.5, dependensi web serta cache Flutter tersedia. [Peluncur](../../scripts/mobile-regression.sh) menyediakan pilihan checks, unit, backend, integration, passkey, web, mobile atau all. Tahap passkey juga memerlukan Chromium Playwright lokal. Tahap backend, integration dan passkey masing-masing membuat PostGIS sementara baru dan memeriksa penanda sebelum menggunakan fixture. Jalankan latihan migrasi terpisah agar data uji API kandidat tetap ada saat proses API pembanding dijalankan.

```sh
scripts/mobile-regression.sh all
scripts/test-isolated.sh --rollback-drill
```

Gunakan [protokol dan templat UAT](uat-33.md) untuk peserta. [Pemeriksa](../../scripts/mobile_uat.py) memvalidasi CSV tanpa terhubung ke perangkat atau layanan. Tujuh tes pemeriksa mencakup perjalanan CSV, penolakan berkas tidak lengkap, data campuran dan duplikat, profil perangkat, batas 95%, penghalang dan pengulangan. Lulus uji pemeriksa hanya menunjukkan aturan bekerja pada fixture.

## Cakupan dan batas hasil otomatis

| Skenario | Sumber bukti lokal | Masih diperlukan |
|---|---|---|
| T01–03, T13, T17–18 | Bukti perangkat, sesi, pemisahan akun serta akses rincian bukti | Dua instalasi dan dua organisasi pada staging |
| T04–07, T14–16 | Antrean, sinkronisasi, tanda terima dan pemulihan lintas API | Putus jaringan, matikan perangkat, cabut akses dan perbarui APK nyata |
| T08–12 termasuk T11a | Riwayat, kalender, pemulihan GPS, alarm dan ruang habis | Shift malam, perangkat terbatas, kamera, reboot dan hemat baterai |
| T19 | Status SOS Android, API, dasbor web | Ukur latensi sampai operator staging |
| T20 | Regresi backup dan [latihan lokal 26](verification-26.md) | Pemulihan lintas host pada kandidat staging |
| R1–R6 | Lihat [36](verification-36.md), [15](verification-15.md) dan [20](verification-20.md) | UAT lintas peran dengan HR dan petugas, termasuk penggantian penugasan |

Tiket [24](verification-24.md) masih memakai inferensi sintetis. [37](verification-37.md) belum membuktikan keamanan pemulihan versi produksi. Pemeriksaan migrasi maju sampai 0108 dan latihan rollback lokal menghasilkan 2, 4 lalu 6 tanda terima unik. Pemeriksaan isolasi staging web dan mobile lulus. Tahan keputusan pilot tiket 34 sampai bukti lengkap dan ditinjau.

## Hasil gelombang ketiga

Peluncur diuji per tahap. Hasil saling tumpang tindih, jangan dijumlahkan sebagai kasus unik.

| Tahap | Hasil |
|---|---|
| Pemeriksa UAT dan isolasi | 7/7 dan kedua pemeriksaan staging lulus |
| Backend | 33/33 lulus dalam 188,38 detik, 24 peringatan |
| Integrasi | 22/22 lulus dalam 94,30 detik, 4 peringatan. Termasuk pemeriksa UAT, indikator, kontrol versi serta pembacaan timeline oleh pemilik dan penolakan organisasi lain |
| Web | 17/17 lulus pada pengaturan versi dan dasbor SOS |
| Flutter | 269/269 lulus dalam 40 detik. Analisis seluruh proyek bersih setelah perbaikan parameter konstruktor, widget dan peta anggota Cleaning |
| Android | APK debug staging sintetis berhasil dikompilasi pada tiket 10 sebelum perbaikan lint terakhir. Tidak dipasang. Keluaran ini tidak dipakai untuk UAT manusia |

Pada putaran pertama, 33 tes backend lulus tetapi peluncur gagal setelah berkas skrip berubah saat proses berjalan. Pengulangan tahap backend pada skrip stabil selesai dengan kode 0. Masih ada peringatan deprekasi Python dan SQLAlchemy. Tidak ada keputusan rilis, pengaktifan kebijakan wajib atau persetujuan UAT.

[Implementasi dan batas uji gelombang 13](uat-wave13.md)
