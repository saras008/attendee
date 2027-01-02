# Regresi dan dasar penilaian 39 tiket

Audit lokal dimulai 2 Januari 2027 WIB. Basis Git API `86b6f0a`, mobile `26d28ea` beserta perubahan di direktori kerja. Pemeriksaan dilakukan pada beberapa snapshot selama pekerjaan paralel. Bukti ini belum mewakili satu kandidat rilis yang dibekukan.

## Membaca hasil

Setiap baris [matriks](matrix-wave14.csv) memiliki tautan implementasi, contoh tes dan rujukan. Nilai coding “tersedia” berarti keluaran utama perangkat lunak tiket tersedia sesuai lingkup. Untuk tiket yang meminta keputusan manusia, ini hanya menilai alat bantu keputusan. Kode parsial hanya dihitung pada daftar sisa. Nomor 28 tidak meminta coding. Kolom prioritas mengikuti backlog dan tidak memengaruhi bobot.

Untuk otomasi, “langsung” mensyaratkan sedikitnya satu kasus utama yang dijalankan pada komponen sasaran di gelombang 14. Contohnya widget yang menjalankan tindakan pengguna, endpoint dengan PostGIS, pengukuran HTTP dan pemulihan data sungguhan di lingkungan uji. Dependensi seperti kamera atau vendor dapat ditiru. “Pendukung” berarti yang lulus hanya pemeriksaan prasyarat, algoritme bantu atau skenario buatan untuk menilai keputusan. Tidak ada klaim seluruh kriteria tiket lulus. Target skala 38 tetap terpisah dari pilot 50 pengguna pada 24. Kelulusan 34 dan 35 memerlukan persetujuan manusia.

Kelompok A dan B pada [checklist produksi](production-checklist.md) harus disahkan oleh pihak berwenang untuk satu kandidat yang sama. Uji teknis tidak mengubah kotak persetujuan.

## Eksekusi yang dapat diulang

Dari akar proyek jalankan `bash scripts/mobile-regression.sh` dengan satu nama rangkaian di bawah. Angka antarjalur tidak dijumlahkan karena ada pengujian yang beririsan.

| Rangkaian | Hasil awal gelombang 14 |
|---|---|
| unit | 103 tes Python, 5 tes alat kinerja, 4 konfigurasi rilis, 1 diagnostik dan 2 simbol lulus |
| checks | Dua tes startup dan 22 tes alat UAT serta kontrak lulus. Sebanyak 90 deklarasi dan 141 kombinasi metode dan rute diperiksa. |
| web | 34 tes pada delapan berkas dan satu tes Chromium luring lulus |
| mobile | 322 tes Flutter, 14 tes jurnal dan segmen serta satu tes lintas bahasa lulus. Analyzer bersih. |

Rangkaian khusus setelah perubahan melengkapi hasil awal. Lihat [monitoring staging](monitor-wave14.md), [login dan pemulihan](deploy-wave14.md) dan [pengukuran HTTP](perf-wave14.md). Pengujian database berikut memakai basis data sementara bertanda khusus. Jangan gunakan pytest langsung dengan konfigurasi pengembangan.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --show-capture=no \
  tests/test_receipt_durability.py \
  tests/test_mobile_health.py::test_health_isolation \
  tests/test_mobile_config.py::test_config \
  tests/test_device_replacements.py::test_lost_recovery_requires_scoped_mfa \
  tests/test_mobile_push.py::test_push_delivery \
  tests/test_support.py::test_cycle tests/test_support.py::test_scope \
  tests/test_face_privacy.py::test_general_consent_never_authorizes_face
```

Seluruh 13 kasus lulus, dengan dua peringatan deprekasi. Tidak ada penghapusan data pada database pengembangan atau produksi.

## Build dan kompatibilitas

- **01** · Enam berkas Cleaning berbeda dari manifest latihan sebelumnya. `python3 mobile/scripts/test_release_pair.py` membuat ulang APK dan AAB 1.0.0+7001 dengan kunci sementara dan URL fiktif. Lokasi lokal `dist/mobile/ticket-01-synthetic-otl49ucn/`. Ketiga ABI arm64-v8a, armeabi-v7a dan x86_64 lulus pemeriksa simbol. Perbandingan manifest awal memakai direktori yang sudah ada sehingga ekspor ditolak. Verifikasi ulang ke subdirektori baru mencocokkan seluruh 313 berkas masukan dengan SHA-256 manifest `590a72784791a3822e721760df1badab57bbd474422e4f3d7a25d90ec52c3161`. [Panduan paket](uat-wave13.md) tetap berlaku. Arsip simulation.zip lulus uji integritas dan mempertahankan mode simulasi. Jangan memakai pasangan ini untuk login, rilis atau UAT resmi.
- **37** · Saat migrasi sedang diperbarui di direktori bersama, salinan pertama mengandung 0125_contract tanpa induk 0124_period. Alembic berhenti. Sesudah kedua berkas tersedia, pemeriksaan heads menunjuk 0125_contract. Pengulangan pada fixture baru berhasil. API kandidat, API lama dari Git 0bab090 dan kandidat kembali menghasilkan enam ID SOS unik. Operasi tertunda terkirim sekali. Pemulihan terisolasi mencocokkan revisi, personel, tiga sesi absensi dan enam SOS. Sumber tidak berubah. Hasil ini tidak membuktikan rollback perangkat dengan dua APK resmi.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --rollback-drill
```

## Sisa implementasi yang perlu dipisahkan dari verifikasi

- **11** · Integrasi SDK Crashlytics staging memerlukan persetujuan privasi. Adapter, filter dan simbol dapat diuji lokal. Belum ada sesi dan laporan vendor aktual.
- **32** · Pengiriman dari runner staging sampai API dan panel tersedia. Belum ada pemicu mandiri sesudah proses Android dihentikan dan pengambilan agregat sesi dari vendor. Belum ada izin untuk mengaktifkan telemetri di produksi.
- **38** · Penjadwal sintetis tersedia sampai 10.000 akun. Jalur HTTP dua proses yang mengukur koneksi hanya mendukung 50 dan 1.000 akun. Sesuaikan beban dan isolasi pekerja setelah bukti representatif tersedia. Tidak ada kenaikan beban pada gelombang ini.

## Pembaruan laporan

Jalankan dari direktori ini. [Daftar hash](evidence-wave14.sha256) mencakup berkas yang dirujuk langsung dan dokumen penghitungan. Hash merekam kondisi saat audit ditulis, tanpa menjamin setiap berkas sama pada semua eksekusi. Perintah pertama membandingkan laporan dengan CSV dan checklist. Perintah kedua memeriksa penghitungan, validasi tautan, pemisahan ukuran, duplikasi dan cakupan checklist. Setelah bukti baru ditinjau, perbarui CSV dan gunakan `python3 audit_wave14.py --write` untuk membuat ulang laporan. Hindari perubahan pada laporan lama ketika definisi atau ruang lingkup berubah.

```sh
python3 audit_wave14.py
python3 -m unittest test_audit_wave14
```
