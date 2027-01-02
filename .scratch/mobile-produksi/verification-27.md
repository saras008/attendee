# Pemeriksaan rilis dan rollback · tiket 27

31 Desember 2026 · basis 0bab090 dan mobile 26d28ea dengan perubahan lokal. [Prasyarat 10](verification-10.md) dan [37](verification-37.md) masih berjalan. Tahan promosi.

## Pemeriksaan lokal

- Enam tes [pemeriksa rilis](../../tests/test_release_review.py) lulus. Repositori Git sementara dengan cabang test-release menguji kegagalan pekerjaan keamanan dan cabang yang tidak diizinkan. Simulasi main dengan hasil gagal juga tidak menghasilkan bukti. Status berhasil hanya membuka tinjauan manual. Tes lain memeriksa kelengkapan pekerjaan, revisi, pin, artefak, UAT dan penghalang.
- Empat tes konfigurasi Android lulus. Pemeriksaan ulang pasangan sintetis 01 berhasil dengan pin uji yang cocok. Pin salah ditolak. Ini hanya memeriksa perilaku pemeriksa. Kandidat lama tidak menyertakan revisi mobile sehingga ditolak untuk tinjauan sebenarnya.
- Migrasi maju sampai 0110_daily_shifts melewati 0109_mobile_push. Uji tiga tahap di PostGIS sekali pakai menghasilkan dua, empat lalu enam ID unik. Tidak ada downgrade. Batas cakupan API pembanding tetap mengikuti tiket 37.
- YAML dibaca dan dependensi lima pekerjaan cocok dengan pemeriksa. Pengujian lokal tidak menjalankan GitHub Actions, publikasi, build image CI atau persetujuan manusia.

```sh
.venv/bin/python -m unittest tests.test_release_review
python3 -m unittest discover -s mobile/scripts -p test_release_config.py
scripts/test-isolated.sh --rollback-drill
```

## Prosedur operator

1. Pastikan sumber Android sudah tercatat pada submodul yang dirujuk induk. Saat diperiksa, induk merujuk e73ff1b sedangkan ruang kerja mobile pada 26d28ea dengan perubahan lokal. Jangan membangun kandidat promosi dari keadaan ini. Tidak ada perubahan referensi Git otomatis.
2. [CI](../../.github/workflows/ci.yml) memerlukan backend, frontend, mobile, security dan recovery berhasil. Recovery membangun image lokal dan menguji rollback dengan riwayat Git lengkap. Build tidak memiliki hak publikasi. Ambil ci-receipt.json dari run main yang disetujui untuk revisi yang diperiksa. Operator wajib memeriksa asal bukti di GitHub. Berkas JSON lokal sendiri tidak membuktikan asal.
3. Gunakan checkout bersih pada revisi yang sama, kunci staging tetap, URL HTTPS nyata yang diizinkan dan PREVIOUS_APK sesuai [01](verification-01.md). Simpan direktori pasangan bertanda tangan dan bukti di luar checkout. Jalankan [UAT 33](uat-33.md) pada APK yang sama. Pastikan staging, revisi layanan dan konfigurasi benar. Jangan memakai APK debug CI untuk persetujuan.
4. QA menjalankan perintah berikut dari akar checkout. Pasok pin SHA-256 publik dari register penanda tangan tepercaya dalam heksadesimal huruf kecil. Jangan mengambil pin dari artefak yang sedang diperiksa. Pemeriksa mencocokkan kembali hash, identitas, versi, tanda tangan APK dan AAB, serta hasil UAT. Status manual_review_only bukan izin distribusi.

```sh
python3 -m scripts.release_review --folder "$PAIR_DIR" --receipt "$CI_RECEIPT" --uat "$UAT_CSV" --pin "$STAGING_CERT_SHA256"
```

5. Konfigurasikan environment mobile-release-review dengan pembatasan main, reviewer independen dan larangan menyetujui sendiri. Reviewer yang berbeda memeriksa bukti asli, mengulang perhitungan dan menetapkan variabel environment MOBILE_REVIEW_BINDING berisi SHA lengkap commit induk, titik dua dan evidence_sha256. Jangan menetapkan variabel ini di tingkat repositori atau organisasi. Pemohon menjalankan workflow_dispatch pada main dengan evidence_sha256. Run memeriksa ulang kelima pekerjaan. Hasil tanpa binding yang cocok ditolak. Kosongkan binding sesudah tinjauan. GitHub harus menerapkan pemisahan kewenangan dan perlindungan environment, yang belum diverifikasi di sini.
6. Persetujuan ini hanya mencatat tinjauan bukti. Perluasan tetap memerlukan keputusan 35. Pantau [indikator 32](verification-32.md) dan [panel 12](verification-12.md). Bila bukti hilang, akses salah, autentikasi atau absensi terganggu, jeda perluasan melalui tiket 10, hentikan distribusi secara terpisah, simpan antrean dan gunakan prosedur manual 37 dengan API kompatibel yang telah disetujui. Jangan memakai snapshot Git latihan sebagai rollback produksi.

Gelombang 15 · [Persyaratan revisi CI dan pemeriksaan dua persetujuan](regression-wave15.md#kompatibilitas).
