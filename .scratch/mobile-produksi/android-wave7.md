# Serah terima Android · gelombang 7

**Hanya verifikasi kemasan lokal.** URL `https://staging.example.test/api/v1` bersifat fiktif. Pasangan ini memakai kunci sekali pakai yang dihapus setelah build. Jangan pasang di perangkat kerja, mengunggah ke Play, mencoba login, atau menggunakannya untuk UAT, pembaruan, maupun izin pilot. Versi 1.0.0+7001 digunakan ulang untuk simulasi tiket 01. Bedakan setiap pasangan dengan hash.

## Langkah untuk pengujian fisik

1. Infrastruktur menyiapkan staging aktif, akun sintetis, kunci staging tetap serta sidik sertifikat yang diperiksa terpisah. Buat APK dan AAB dari sumber yang sama sesuai [tiket 01](verification-01.md). Untuk uji pembaruan, cocokkan jalur distribusi dan sertifikat, sertakan APK lama dan naikkan versionCode.
2. Dari akar proyek periksa pasangan resmi. `PAIR_DIR` berisi internal.apk, upload.aab dan verification.json. `STAGING_PIN` berasal dari Infrastruktur, bukan dari paket yang diperiksa. Lanjut hanya bila kedua perintah berhasil.

   ```sh
   python3 mobile/scripts/release_pair.py recheck "$PAIR_DIR" "$STAGING_PIN" &&
   shasum -a 256 "$PAIR_DIR/internal.apk"
   ```

3. Salin [lembar observasi kosong](android-wave7-field.csv) per profil perangkat. Simpan waktu dengan zona, kondisi awal dan hasil aktual lulus, gagal atau tertahan. Gunakan ID bukti tersamarkan. Jangan sertakan foto, koordinat, kontak, identitas atau token. Ikuti [checklist fisik](physical-checklist.md), termasuk skenario tambahan GPS, kamera, pengingat saat hemat baterai dan reboot, shift malam, teks 200% dan tema. Pulihkan pengaturan setelah uji. Jangan hapus antrean yang belum direkonsiliasi.
4. Lembar tersebut memuat 21 skenario T termasuk T11a dan enam skenario peran R. Operator menjalankan T20 pada host pemulihan terisolasi. Untuk penilaian resmi buat CSV peserta terpisah sesuai [UAT 33](uat-33.md). Jangan masukkan lembar observasi ke alat UAT. Ulangi UAT bila kandidat berubah.
5. Bila ada kehilangan bukti, duplikasi, kebocoran antar akun atau kegagalan tugas kritis, tahan kandidat, laporkan ID bukti dan pertahankan data untuk rekonsiliasi. [Keputusan 34](verification-34.md) memerlukan pemeriksaan bukti serta persetujuan manusia sebelum observasi pilot.

## Reproduksi lokal

Dari akar proyek dengan Flutter dan Gradle tersedia dalam cache, jalankan rangkaian uji berikut. Setiap build menggunakan kunci acak dan direktori baru. Hasil hash artefak akan berbeda antarpengulangan.

```sh
(cd mobile && flutter analyze --no-pub && flutter test --no-pub --concurrency=2 -r expanded)
python3 -m unittest discover -s mobile/tool -p test_performance.py
python3 -m unittest discover -s mobile/scripts -p test_release_config.py
(unset PREVIOUS_APK && python3 mobile/scripts/test_release_pair.py)
```

## Hasil lokal · 1 Januari 2027 WIB

Flutter 3.50.1, mobile 26d28ea dengan perubahan lokal. Analisis bersih. Lulus 293 pengujian Flutter, 4 pengujian konfigurasi rilis dan 3 pengujian alat ukur performa. Build menghasilkan pasangan staging sintetis `com.smartattendance.employee.staging` dan lolos pemeriksaan paket, versi serta penandatangan. Gradle memperingatkan kompatibilitas plugin Kotlin dan penggunaan API Java lama. Pengujian ini tidak melibatkan ponsel, login, pengiriman atau publikasi.

[Hasil pemeriksaan](../../dist/mobile/ticket-01-synthetic-fm565kmg/verified/verification.json) • [Manifest sumber](../../dist/mobile/ticket-01-synthetic-fm565kmg/SOURCE.sha256) dengan 306 berkas cocok saat pengulangan hash. SHA-256 manifest `20b8a311ffc378b5eceb6d713411773b60b0d178a0741e8edf177c06720e6d0a`.

| Berkas sintetis | Byte | SHA-256 |
|---|---:|---|
| [internal.apk](../../dist/mobile/ticket-01-synthetic-fm565kmg/verified/internal.apk) | 88,743,118 | `3007d59d2d8a2f0013df7f998f0c88023ca8de6fd7a0070da4adc7fba3796d0f` |
| [upload.aab](../../dist/mobile/ticket-01-synthetic-fm565kmg/verified/upload.aab) | 79,079,291 | `1468fbae666f5cc48a33d5f3dad4dbe7fb5dde6823e853d52334ea2a7548f8b8` |
