# Gelombang 9 · persiapan kandidat dan lima peran

1 Januari 2027 WIB · basis backend 86b6f0a dan mobile 26d28ea dengan perubahan lokal. Pengujian tanpa pengguna nyata, kamera fisik, DNS publik, unggahan atau distribusi. Tahan pilot dan rilis. Belum ada kandidat resmi dari revisi bersih dengan penanda tangan staging tetap.

## Otomasi untuk 36

Jalankan dari akar proyek dengan PostGIS lokal sekali pakai, dependensi Python dan Flutter tersedia.

```bash
bash scripts/mobile-regression.sh roles
bash scripts/mobile-regression.sh mobile
```

[Suite peran](../../scripts/mobile-regression.sh) menjalankan 13 kasus dengan FastAPI dan PostGIS. Pengujian Flutter memakai perangkat lunak tiruan sehingga hasil kedua lapisan belum membuktikan perjalanan pengguna dari aplikasi ke staging langsung. Pertahankan [uji lapangan](physical-checklist.md).

| Peran | Pemeriksaan otomatis | Bukti tambahan saat UAT |
|---|---|---|
| R1 Security | Patroli malam, foto titik, penerimaan serah terima | QR fisik, titik gagal dan penolakan pulang sebelum serah terima |
| R2 Cleaning | Foto checklist, masalah, penggantian petugas paket bersama | Putus jaringan saat kirim, pulihkan, cocokkan area dan inspeksi |
| R3 Driver | Perjalanan bertanda tangan, konflik bukti dan izin yang dicabut | Periksa awal dan akhir, KM serta order saat kendaraan berhenti |
| R4 Staff | Jadwal terbit, larangan memutus sendiri, pembatalan | Cek status setelah masuk kembali dan pengajuan tunggal |
| R5 Supervisor | Akses bawahan, pergantian atasan saat dialog terbuka, tinjauan darurat independen | Beralih Saya dan Tim Saya di perangkat dengan hak berubah |

[Kasus baru](../../tests/test_mobile_role_transfer.py) memakai dua sesi supervisor tetap, satu staf dan HR untuk mengubah hubungan pelaporan. Uji darurat terpisah memakai pengaju admin dan HR sebagai peninjau. Keputusan supervisor sesungguhnya untuk keadaan darurat masih perlu uji lapangan.

## Paket 33 dan pemeriksaan staging

[Pembuat paket](../../scripts/mobile_test_kit.py) memeriksa konfigurasi Compose sintetis dan skema login lalu memeriksa ulang tanda tangan, identitas paket, versi, hash APK dan AAB. [Alat build](../../mobile/scripts/release_pair.py) mencatat SHA-256 dari teks API_BASE_URL di verification.json. Nilai ini diperiksa terhadap alamat independen operator. Metadata memerlukan sumber build terpercaya dan tidak membuktikan host yang dihubungi APK sewaktu berjalan. Periksa juga host efektif di staging resmi.

Dari checkout bersih dengan pasangan staging yang sudah disetujui, pin yang diperoleh terpisah, dan alamat API staging persis seperti saat build, jalankan

```bash
.venv/bin/python -m scripts.mobile_test_kit "$PAIR_DIR" "$NEW_KIT" --pin "$STAGING_PIN" --endpoint "$STAGING_API_BASE_URL"
```

Direktori sumber memuat internal.apk, upload.aab dan verification.json. Pilih jalur ZIP baru di penyimpanan QA terbatas. Alat tidak menimpa berkas yang ada. ZIP memuat ringkasan kandidat, panduan, 27 skenario observasi dan 63 baris UAT kosong untuk QA dan 14 peserta. APK dan AAB tetap terpisah. Sebelum memasang, pastikan versi API dan hash APK sesuai ringkasan. Catat hanya ID bukti tersanitasi. [Evaluasi UAT](uat-33.md) hanya menerima kandidat staging. Keputusan manual tetap melalui [34](verification-34.md).

Simulasi lokal menggunakan URL fiktif, kunci sementara dan awalan simulation yang ditolak evaluator. Simulasi mengambil pin dari metadata internal hanya untuk memeriksa konsistensi. Jangan instal atau gunakan untuk UAT.

```bash
(unset PREVIOUS_APK && python3 mobile/scripts/test_release_pair.py)
.venv/bin/python -m scripts.mobile_test_kit "$TRIAL_DIR/verified" "$TRIAL_DIR/simulation.zip" --rehearsal
```

## Hasil lokal

- PostGIS terisolasi menyelesaikan 13/13 kasus peran dalam 776,62 detik dengan dua peringatan deprekasi. Pada percobaan pertama, proses pembungkus mengembalikan kode 2 setelah pytest selesai karena berkas pembungkus berubah selama eksekusi. Bagian suite kini dibaca utuh sebelum dijalankan. Uji pembungkus memakai salinan sekali pakai memeriksa status 0 dan 1 tetap diteruskan walau isi skrip berubah. Pengulangan PostGIS dari salinan tetap lulus 13/13 dalam 302,67 detik dengan dua peringatan deprekasi dan kode keluar 0.
- Pengulangan 83 tes unit tanpa basis data lulus. Hasil ini bertumpang tindih dengan tes konfigurasi, diagnostik dan UAT di bawah.

- Flutter Analyze bersih. Sebanyak 306/306 tes Flutter lulus. Skrip sempat berubah saat pengujian pertama dan mengembalikan galat shell setelah keluaran Flutter. Pengulangan penuh dari salinan skrip tetap selesai dengan kode keluar nol.
- Dua pemeriksaan Compose sintetis, dua tes startup, tujuh tes UAT, tiga tes pembuatan paket dan empat tes konfigurasi build lulus. Tiga tes paket memalsukan pemeriksaan tanda tangan. Pemeriksaan nyata dilakukan terpisah pada pasangan sintetis.
- Gradle membangun kedua artefak staging 1.0.0+7001 dengan URL fiktif. Pemeriksaan paket, hash, tanda tangan dan larangan Crashlytics lulus pada APK serta AAB. Dua pemeriksa build, release_pair.py dan VerifyBundle.java, berubah setelah salinan awal dan dipakai kembali saat pemeriksaan akhir. Dari 307 berkas dalam manifest sumber, 305 lainnya masih cocok saat pemeriksaan. Kunci sementara hanya berada di direktori build yang dibersihkan otomatis.
- [ZIP simulasi](../../dist/mobile/ticket-01-synthetic-z3ajawip/simulation.zip) memuat empat berkas. [Manifest sumber](../../dist/mobile/ticket-01-synthetic-z3ajawip/SOURCE.sha256) dan [hasil verifikasi](../../dist/mobile/ticket-01-synthetic-z3ajawip/verified/verification.json) disimpan bersama pasangan artefak lokal di luar Git. Tidak ada persetujuan manual, pengujian fisik atau CI jarak jauh.

| Artefak sintetis | Byte | SHA-256 |
|---|---:|---|
| internal.apk | 88.906.958 | `93f8a18620cdf82337d9fdfd88cd9e44efe401f3b89da783739bfe4331e7ac04` |
| upload.aab | 79.139.948 | `2b91ad550c12e05606e721bc2adb98d47fcdd9278894b06bc9c5fdabfde7c571` |
