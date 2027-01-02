# 34 · Pemeriksaan izin pilot

**Tahan pilot.** Pada 31 Desember 2026 register [belum diisi](pilot-register-34.json) dan [hasil aktual](decision-34.json) memberi `hold`, kode 1. Organisasi, lokasi, versi, peserta dan penanggung jawab aktual belum ditetapkan. Bukti lengkap 29, UAT perangkat fisik 33, pemulihan lintas host, APK/AAB staging resmi, daftar piket, fallback serta keputusan bertulis Q78 belum dilampirkan untuk satu kandidat. Pemilik produk dan Operasional meninjau bersama fungsi terkait. Pemeriksa manusia belum menandatangani. Registrasi, biometrik dan pilot 04 tidak diaktifkan.

## Reproduksi lokal

Basis Git `0bab090` dengan perubahan lokal, macOS, Python 3.14. Tanpa basis data, perangkat atau pengiriman. Pemeriksa otomatis menggunakan [kode 34](../../scripts/pilot_readiness.py) dan [tes](../../tests/test_pilot_readiness.py).

```sh
.venv/bin/ruff check scripts/pilot_readiness.py tests/test_pilot_readiness.py
.venv/bin/python -m unittest tests.test_pilot_readiness tests.test_mobile_uat
.venv/bin/python -m scripts.pilot_readiness check .scratch/mobile-produksi/pilot-register-34.json
```

Ruff bersih, 17 tes lulus. Simulasi dengan satu bukti hilang memakai staging 1.1.0 build 42, lokasi `00000000-0000-0000-0000-000000000002`, batas 45 peserta dan penanggung jawab `ops-1`. Saat bukti keaktifan wajah 29 dihapus, keputusan berubah dari `approved` menjadi `hold`, tanpa referensi izin. Kedua hasil sintetis diterima melalui JSON oleh model Permit 04. Pengujian memalsukan verifikasi sertifikat hanya di fixture sementara. Tanpa pin staging pasangan sintetis ditolak. Bukti simulasi tidak berlaku untuk memulai pilot.

## Pemeriksaan kandidat nyata

Simpan register di ruang terbatas. Gunakan pin SHA-256 sertifikat staging resmi huruf kecil yang diverifikasi terpisah oleh Infrastruktur. Gunakan Python dengan Android SDK dan Java sesuai tiket 01.

```sh
.venv/bin/python -m scripts.pilot_readiness init "$REGISTER"
.venv/bin/python -m scripts.pilot_readiness init-operations "$OPS"
.venv/bin/python -m scripts.pilot_readiness check "$REGISTER" --pair "$PAIR_DIR" --staging-pin "$STAGING_PIN" --uat "$UAT_CSV" --operations "$OPS" --receipt "$CI_RECEIPT" --endpoint "$STAGING_URL"
```

1. Jalankan kedua perintah init sekali. Lengkapi [bukti operasional](ops-wave11.md) dan gunakan checkout bersih sesuai CI. Isi UUID organisasi dan 1–2 lokasi unik, alias petugas, batas 20–50 peserta serta 14 hari observasi. Pemeriksa menerapkan batas konservatif nol SEV-1/2 terbuka sebelum pilot. Periksa otorisasi lokasi, daftar peserta dan piket secara manual.
2. Lengkapi setiap bukti [checklist A](production-checklist.md) dengan rujukan `EV-` diikuti 4–9 digit ke dokumen tetap yang ditinjau. Gunakan rujukan baru jika dokumen berubah. Jangan simpan kontak pribadi, foto atau token dalam register.
3. Jalankan check dengan direktori pasangan 01 dan CSV asli 33. Pemeriksa memanggil recheck 01, memeriksa hash dan menghitung ulang UAT untuk kandidat berdasarkan SHA-256 APK. Kode 2 berarti masukan gagal dibaca, kode 1 berarti tahan. Keduanya menghentikan proses. Setelah bukti lengkap, hasil masih tertahan sampai semua persetujuan tersedia.
4. Tujuh fungsi meninjau materi yang sama. Catat untuk setiap fungsi `decision` bernilai `approved` hanya setelah disetujui, `reference` unik, `at` seperti `2026-12-01T10:20:00+07:00` dan `scope_sha256` dari pemeriksaan. Pemilik produk memutuskan terakhir. Ulangi check. Perubahan lingkup, rujukan, manifest atau CSV membatalkan persetujuan sebelumnya.
5. Verifikasi identitas, kewenangan, keaslian dokumen dan keputusan terakhir di sistem tepercaya. Alat lokal memeriksa konsistensi dan tidak mengautentikasi pemberi keputusan. Hanya hasil kode 0 yang telah ditinjau boleh dipakai sebagai `permit` tiket 04. Izin ini tidak mencakup distribusi massal.

[Pemeriksaan konfigurasi sebelum deployment dan pemulihan](deploy-wave13.md) · Gelombang 13.

Gelombang 15 · [Kompatibilitas izin dan persetujuan](regression-wave15.md#kompatibilitas). Ekspor ulang izin lama dari pemeriksa 34. Jangan menambahkan waktu secara manual.
