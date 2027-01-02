# Paket UAT mandiri · gelombang 13

Berkas latihan ada di `dist/mobile/uat-wave13/latihan.zip`. Ekstrak seluruh arsip dan buka **MULAI.html** di browser. Dapat digunakan saat luring. Mode SIMULASI hanya untuk berlatih mengisi formulir. Dilarang memasang APK sintetis, login atau memakai data ini untuk persetujuan.

1. Koordinator memegang satu draf utama. Gunakan PERANGKAT.md untuk persiapan dan salin observasi.csv per perangkat. Catat kondisi dan kode bukti tersamarkan. Jangan masukkan foto, lokasi, nomor telepon, kredensial atau nama asli.
2. QA memiliki 21 tugas. Setiap peserta dari enam peran mempunyai satu tugas kritis dan dua rutin, total 63 tugas. Pilih peserta dan tugas. Isi durasi, perangkat, bantuan, penghambat dan kode unik misalnya EV-0001. Gunakan Catat percobaan. Pilih kembali tugas yang sama untuk menambah percobaan tanpa menghapus hasil awal.
3. Unduh draf sebelum menutup halaman. Berkas JSON dipegang koordinator di penyimpanan privat. Formulir tidak memakai akun, server atau simpan otomatis. Buka kembali draf di halaman kosong dari kandidat dan revisi API yang sama. Hindari beberapa penulis untuk satu draf.
4. Saat semua tugas tercatat unduh CSV lengkap. Periksa 35 tugas kritis, kelima profil perangkat, seluruh penghambat dan minimal 27 dari 28 tugas rutin awal tanpa bantuan. Hasil angka tidak membuktikan keaslian observasi. Tinjau bukti bersama QA dan HR.
5. Untuk kandidat resmi gunakan checkout bersih dan pasangan staging yang terverifikasi. Cocokkan sertifikat dengan pin independen serta alamat API staging. Jalankan dari akar proyek.

```sh
.venv/bin/python -m scripts.mobile_test_kit "$PAIR" "$OUTPUT" \
  --pin "$STAGING_CERT_SHA256" --endpoint "$STAGING_API_URL"
```

Paket resmi juga membawa pemeriksa Python mandiri dan perintah terikat kandidat di PETUNJUK.txt. Simulasi tidak membawa pemeriksa kelulusan. [Pembuat paket](../../scripts/mobile_test_kit.py) memeriksa ulang perubahan artefak selama verifikasi. Berkas keluaran lama tidak ditimpa.

## Verifikasi

Enam [tes paket](../../scripts/test_mobile_kit.py) lulus. [Tes Chromium](../../scripts/test_kit_browser.py) dengan jaringan mati dan lebar 360 piksel menguji pencatatan, pemulihan draf, penolakan duplikat serta perbedaan API, ekspor 63 tugas ditambah satu pengulangan dan pencocokan dengan pemeriksa Python. Template berasal dari [matriks](test-matrix.md) dan [jadwal](uat-33.md). Ulangi dengan `.venv/bin/python -m unittest scripts.test_mobile_kit scripts.test_kit_browser`. Generator simulasi memakai pasangan sintetis gelombang 12. Pemeriksaan integritas ZIP lulus. Belum ada hasil dari peserta lapangan.
