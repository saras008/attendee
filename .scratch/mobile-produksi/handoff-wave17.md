# Gelombang 17 · Serah terima Ops dan UAT

**Keputusan tetap tahan.** Kedua paket dapat dipakai tanpa DNS, TLS atau perangkat untuk persiapan dan latihan. Tidak ada APK, kunci, kredensial maupun data peserta. Ekstrak ke folder terpisah. Jangan menimpa catatan pengujian sebelumnya.

| Paket | Cara mulai |
|---|---|
| [Deployment](../../dist/mobile/wave17/deployment.zip) | Buka MULAI.md. Pilih topologi bersama Ops. Salin keputusan.csv dan simpan bukti di luar repositori. Ada delapan syarat pilot, empat syarat distribusi dan tiga pemeriksaan pada setiap tahap 5%, 20%, 50% dan 100%. Seluruh 24 baris tertahan. |
| [Latihan UAT](../../dist/mobile/wave17/latihan-uat.zip) | Buka MULAI.html. Mode SIMULASI memakai identitas pasangan sintetis yang diverifikasi ulang. Tidak dapat dipakai untuk login, instalasi, persetujuan atau data UAT asli. |
| [Sidik arsip](../../dist/mobile/wave17/SHA256SUMS) | Dari folder arsip jalankan shasum -a 256 -c SHA256SUMS pada macOS. Ulangi di dalam tiap folder setelah ekstraksi. Cocokkan nilai dari sumber tepercaya sebelum menggunakan dokumen. |

## Praktik mandiri

1. Koordinator membuka halaman offline dan memeriksa label SIMULASI. Coba satu tugas, unduh draf, buka ulang halaman kosong dan pulihkan draf. Satu draf induk untuk seluruh tim. Tidak ada simpan otomatis.
2. QA memiliki 21 tugas. Empat belas peserta masing-masing memiliki tiga tugas. Salin observasi.csv untuk 27 skenario per perangkat. Simpan seluruh percobaan ulang dengan kode bukti anonim dan unik.
3. Periksa 35 tugas kritis, 28 tugas rutin dengan minimal 27 berhasil mandiri pada percobaan pertama, kelima profil Android dan tidak adanya penghambat. Jangan sertakan nama, foto, lokasi presisi, token, kata sandi atau log mentah.
4. Setelah kandidat staging resmi tersedia, buat paket baru dari checkout bersih. Lihat [prosedur sebelumnya](uat-wave13.md) dan [tinjauan kandidat](verification-27.md). Draf latihan harus dipisahkan dari draf staging. Izin pilot dan perluasan tetap memerlukan peninjauan manusia.

## Reproduksi

Jalankan dari akar proyek dengan tujuan baru. PAIR_SYNTHETIC menunjuk ke folder pasangan uji bertanda tangan yang berisi internal.apk, upload.aab dan verification.json.

```sh
bash scripts/mobile-regression.sh deployment
.venv/bin/python -m scripts.deployment_kit deployment.zip
.venv/bin/python -m scripts.mobile_test_kit "$PAIR_SYNTHETIC" latihan-uat.zip --rehearsal
.venv/bin/python -m unittest scripts.test_kit_browser
```

Untuk staging resmi hilangkan opsi --rehearsal dan masukkan pasangan staging resmi, --pin dan --endpoint sesuai prosedur. Paket resmi menyertakan pemeriksa Python. Gunakan hasil CSV asli setelah peninjauan bukti.

## Verifikasi lokal

14 tes identitas, tanda terima dan paket serta 15 tes Compose lulus. Dua pemeriksaan startup dan 24 tes kontrak serta UAT lulus. Chromium menguji pengisian, draf, kegagalan kritis, ekspor dan pemulihan. Berkas HTML hasil akhir dibuka juga pada Chromium tanpa jaringan dengan lebar 360 piksel. Label SIMULASI, penghitung 0/63, ekspor terkunci dan tidak ada permintaan jaringan terkonfirmasi. Semua checksum internal cocok.

```
3463bd740eb742c0ae8d6fc38bd9898e69ad07ee5a37b46cf755da1bb41e1d0d  deployment.zip
b24310e6a723afd24a454e53c0c7046f8931d563eab3bb77af5baab274826e7e  latihan-uat.zip
```
