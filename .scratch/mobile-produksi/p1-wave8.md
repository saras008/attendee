# Gelombang 8 · P1 dan P2

1 Januari 2027 WIB · perubahan lokal. Tidak ada perubahan skema basis data, pemasangan perangkat, pengumpulan lapangan, persetujuan pilot atau publikasi.

## [09](issues/09-performa.md) · Pengukuran perjalanan terpisah

[Alat profil](../../mobile/tool/performance.py) menerima opsi `--gps-trip` untuk satu perjalanan aktif yang sah. Jangan masukkan identitas, rute, koordinat atau isi transaksi. Gunakan kontrol dengan durasi dan kondisi yang sama. Contoh sintetis berikut menunjukkan bentuk data.

```json
{
  "duration_minutes": 45, "continuous_gps": true,
  "consent": true, "active_indicator": true, "stopped_after_trip": true,
  "app_drop_points": 9, "control_drop_points": 2,
  "upload_bytes": 23456, "fix_ms": [420, 480, 505]
}
```

Jalankan `python3 mobile/tool/performance.py --gps-trip perjalanan.json`. Hasil memuat jumlah sampel, P95 waktu mendapatkan posisi, unggahan dan tambahan pemakaian baterai. Alat menolak kolom asing. Tidak ada hasil lulus untuk GPS kontinu. Kode keluar 1 menandakan penghalang persetujuan, indikator aktif atau penghentian GPS, atau masukan tidak sah. Profil ringan delapan jam tetap menjalani [pemeriksaan terpisah](verification-09.md). Perlu pengukuran fisik semua kelas perangkat, termasuk RAM 3 GB.

## [12](issues/12-monitoring.md) dan [21](issues/21-peringatan.md) · Diagnostik dan kesegaran sumber

[API](../../app/services/mobile_health.py) memanfaatkan ekspor 32 di MOBILE_PILOT_EXPORT_DIR yang sudah dipakai [insiden](verification-21.md). Jalankan dengan direktori operator baca-saja dan berkas UUID organisasi yang diganti secara atomik. Jangan gunakan contoh sintetis di produksi. Tidak ada koneksi langsung ke Crashlytics. Aktivasi diagnostik tetap menunggu peninjauan [ADR 0037](../../docs/adr/0037-diagnostik-mobile.md).

- Hanya organisasi dan kantor yang sah boleh menyumbang agregat. Semua lokasi diperiksa dengan satu kueri, termasuk lokasi tanpa peringatan.
- [Panel perangkat](../../frontend/src/components/settings/mobile-health.tsx) menampilkan proporsi sesi bebas crash terhadap sesi terukur, jumlah sesi terukur terhadap seluruh sesi, periode sumber dan waktu laporan diagnostik terlama. Persentase tidak tersedia jika salah satu kelompok tidak terukur, laporan diagnostik lebih dari lima menit, kantor tidak sah atau ekspor tidak bisa dibaca. Statistik kontak perangkat tetap memakai 24 jam.
- Insiden memakai batas 30 detik untuk sumber kritis dan lima menit untuk lainnya terhadap waktu pemeriksaan server. Sinyal sah yang sudah diketahui tetap terlihat saat data sebagian. SOS dan perintah retry tidak berubah. Pulihkan perilaku tanpa agregat dengan melepas sumber ekspor. Ini juga menonaktifkan sinyal pilot pada insiden.
- Pembaruan ekspor masih oleh operator. Kualitas sumber, pelaporan produksi otomatis dan latihan piket belum diverifikasi. [Rekonsiliasi lokal](p0-wave8.md) hanya memakai lingkungan sintetis.

## [35](issues/35-perluasan.md) · Duplikasi lintas tahap

[Evaluator](../../app/services/pilot_rollout.py) menyimpan riwayat ID transaksi, tindakan per penugasan, tanda terima dan lingkup rekaman server selama evaluasi pilot hingga perluasan 5%, 20%, 50%, 100%. Penggunaan ulang lintas periode menahan perluasan. Pulang setelah shift malam dapat memakai rekaman masuk yang sama pada penugasan dan lokasi yang sama. Tujuh persetujuan nyata, pengukuran lapangan 14 hari dan kapasitas tujuan tetap diperlukan. Tahan distribusi.

## [39](issues/39-penyempurnaan.md) · Tampilan malam

[Beranda](../../mobile/lib/features/home/presentation/dashboard_screen.dart) dan [driver](../../mobile/lib/features/driver/presentation/driver_dashboard.dart) sekarang mengikuti tema shell dan warna organisasi. [Tema lapangan](../../mobile/lib/app/theme/app_theme.dart) diperluas ke rute absensi, verifikasi dan swafoto, kamera dokumentasi serta patroli. Kamera di luar shell memakai palet dasar sistem. Warna status sukses dan peringatan memiliki pasangan untuk kondisi malam. Pergantian tema saat kamera terbuka diuji setelah memperbaiki perbedaan pewarisan gaya tombol. Tidak ada perubahan keputusan verifikasi, izin atau penyimpanan.

Pengujian di ukuran 360 × 800 dengan skala teks 200% mencakup lima jenis beranda dan layar kamera dengan sumber gambar tiruan. Hasil ini tidak mencakup semua keadaan konten, seluruh rute aplikasi atau kamera fisik. [Kajian iOS](verification-39.md) tetap awal hingga Android stabil. Tidak ada pengeluaran atau porting iOS.

## Pengulangan

```sh
python3 -m unittest discover -s mobile/tool -p test_performance.py
.venv/bin/python -m unittest tests.test_pilot_rollout tests.test_pilot_handoff tests.test_pilot_metrics
bash scripts/test-isolated.sh tests/test_mobile_health.py
(cd frontend && npm test -- src/components/settings/mobile-health.test.tsx)
(cd mobile && flutter test --no-pub test/features/home/app_shell_test.dart test/core/identity/field_theme_test.dart test/features/biometric/evidence_capture_screen_test.dart)
```

Lulus lokal untuk lima tes profil, 25 tes evaluasi termasuk metrik dan izin, dua tes panel web, 21 tes tema dan navigasi serta tiga tes kamera. Sebagian tes juga masuk regresi terintegrasi, hindari penjumlahan ganda.

Pengujian agregat lokal dengan jawaban database tiruan mengonfirmasi 99,5% sesi bebas crash untuk 200 sesi terukur, penandaan data kritis sesudah 31 detik dan penolakan agregat untuk kantor berbeda. Lihat [regresi terintegrasi](integration-wave8.md) untuk hasil PostGIS pada snapshot gabungan. Seluruh 301 tes Flutter dan 310 tes web lulus pada pengulangan akhir, termasuk pengujian yang tercatat di atas.
