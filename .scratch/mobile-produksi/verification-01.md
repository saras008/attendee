# Distribusi Android · verifikasi lokal 01

Basis mobile 26d28ea dengan perubahan lokal. Pemeriksa Codex, 31 Desember 2026. Uji tanpa ponsel, login, kunci produksi atau unggahan.

Dari akar proyek dengan cache Flutter dan Gradle tersedia, jalankan berikut.

```sh
bash -n mobile/scripts/build_release.sh
python3 -m unittest discover -s mobile/scripts -p test_release_config.py
python3 mobile/scripts/test_release_pair.py
```

Sintaks Bash valid. Empat tes konfigurasi lulus, termasuk URL lintas lingkungan, versi tidak sah, kunci staging kosong, pembatasan penggantian perangkat dan format tanda tangan. Ruff bersih pada tiga skrip Python rilis. Percobaan pertama menghasilkan APK dan AAB, lalu ditolak pemeriksa karena Build Tools 37 menggunakan awalan V2 Signer. Pembaca kini mengenali dua format dan tetap menolak penanda tangan ganda, sertifikat debug serta ketiadaan tanda tangan v2/v3 yang valid.

## Batas penerimaan

Uji sintetis menggunakan https://staging.example.test/api/v1, kunci sementara sekali pakai dan kedua opsi perangkat aktif. Jangan distribusikan artefak tersebut. Untuk pengujian sesungguhnya, siapkan URL staging aktif dan kunci staging tetap. Gunakan PREVIOUS_APK dengan jalur absolut APK lama dari jalur distribusi yang sama. Pilih BUILD_NUMBER lebih tinggi dari versionCode aktual termasuk offset ABI versi lama. Pemeriksa menolak perubahan sertifikat, nomor yang tidak naik dan direktori kandidat yang sudah ada.

[Uji fisik](physical-checklist.md) pada RAM 3 GB, login, kompatibilitas pembaruan dan jalur internal Play masih terbuka. Play dapat memakai sertifikat penandatanganan aplikasi yang berbeda dari kunci unggah. Jangan campur kedua jalur pada uji pembaruan. Pertahankan kandidat sebelumnya. Tahan perluasan jika autentikasi, absensi, integritas bukti atau stabilitas memburuk.

## Hasil pengulangan

Lulus. APK universal 88,1 MB dan AAB 78,6 MB memiliki ID com.smartattendance.employee.staging, versi 1.0.0+7001 dan sertifikat yang sama. Seluruh 279 berkas dalam [manifest sumber](../../dist/mobile/ticket-01-synthetic-jj2mopsj/SOURCE.sha256) cocok dengan ruang kerja saat pemeriksaan ulang. Kedua hash artefak sesuai [laporan verifikasi](../../dist/mobile/ticket-01-synthetic-jj2mopsj/verified/verification.json). Alat Android dan Java memberi peringatan kompatibilitas plugin Kotlin dan API Java yang akan dihentikan. Kunci sementara tidak disimpan dalam hasil.

[Gelombang 14 · bukti dan batas verifikasi](regression-wave14.md)
