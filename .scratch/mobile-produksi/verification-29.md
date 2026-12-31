# Tiket 29 — privasi dan evaluasi wajah

Berjalan · Pemeriksa teknis Codex · basis server 0bab090 dan mobile 26d28ea dengan perubahan lokal. [Tiket](issues/29-privasi.md) · [Protokol dan matriks data](../../docs/mobile-privacy-validation.md) · [Progres](progress.md)

**Keputusan produksi tetap nonaktif.** Tidak ada ambang sah dari pemilik risiko, dataset berizin atau hasil validasi independen. Angka pengujian di bawah menghitung kasus perangkat lunak. Angka tersebut tidak menyatakan tingkat akurasi wajah.

| Pemeriksaan | Hasil lokal |
| --- | --- |
| Persetujuan | Register membedakan izin umum, izin wajah dan penolakan. Persetujuan tanpa masa berlaku ditolak. Pengguna tanpa izin aktif, termasuk saat sesi sudah terbit sebelum pencabutan, tidak bisa melanjutkan. Bukti keputusan tetap di berkas eksternal. |
| Retensi | Template kedaluwarsa tidak dapat dipakai. Penahanan melindungi template, skor dan audit terkait. Setelah dilepas, pembersihan tetap bekerja meski biometrik dimatikan. Uji GPS, akses foto kedaluwarsa, objek bersama dan kegagalan penyimpanan memakai data sintetis. |
| T11 | Tiga penolakan beruntun memberi 429 dan Retry-After, termasuk pada sesi yang sudah terbuka. Akses akun masih berfungsi. Pada simulasi 61 detik sesi baru tersedia. UI menyebut supervisor dan HR. Pengajuan darurat perlu pemeriksa independen. |
| Pencocokan dan keaktifan | Uji perbandingan vektor sama, berbeda, nilai tidak valid, ambang belum dikalibrasi, pencahayaan buruk, frame statis, deteksi tidak lengkap, tantangan salah dan nonce salah. Perhitungan FAR, FRR, APCER dan BPCER serta interval Wilson diuji dengan hitungan buatan. |
| Restore | 29 tabel dibandingkan, termasuk enam tabel privasi dan biometrik. Replika fisik dan dua kandidat sementara dalam satu kontainer. Backup lama serta SOS berubah diblokir. Backup lengkap lulus. Latihan tidak mengisi setiap tabel dan tidak menggantikan uji pemulihan objek eksternal. |

## Reproduksi

PostGIS 16-3.5 sementara, data sintetis, tanpa database pengembangan atau produksi. Regresi 69 tes backend lulus dengan 20 peringatan deprecasi. Sesudah penambahan penolakan eksplisit, tujuh tes terarah lulus. Satu tes web, pemeriksaan TypeScript, 56 tes Flutter dan analisis Dart terarah lulus. Tidak menjumlahkan pengulangan.

```sh
scripts/test-isolated.sh tests/test_biometric_retention.py tests/test_biometric_verification_api.py tests/test_biometrics_units.py tests/test_retention_jobs.py tests/test_retention_policy.py tests/test_biometric_feature_flag.py tests/test_privacy_cases.py tests/test_attendance_continuity.py tests/test_attendance_api.py::test_enrolled_employee_checks_in_without_biometric_when_feature_disabled tests/test_face_privacy.py tests/test_config.py tests/test_face_evaluation.py
scripts/test-isolated.sh tests/test_face_privacy.py tests/test_privacy_cases.py tests/test_biometric_retention.py
scripts/test-isolated.sh --receipt-drill
(cd frontend && ./node_modules/.bin/vitest run src/components/settings/privacy-register.test.tsx && ./node_modules/.bin/tsc --noEmit --incremental false)
(cd mobile && flutter test --no-pub --reporter expanded test/core/error/app_exception_mapper_test.dart test/features/biometric test/features/attendance)
work=$(mktemp -d)
(cd mobile && python3 scripts/clean_source.py "$work/mobile")
(cd "$work/mobile" && flutter pub get --offline --enforce-lockfile && flutter build apk --debug --no-pub --target-platform android-arm64 --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1 --dart-define=DEVICE_PROOFS_ENABLED=true --dart-define=DEVICE_REPLACEMENT_ENABLED=true)
```

[APK staging debug ARM64](../../dist/mobile/ticket-29/staging-privacy-debug.apk) · [Manifes](../../dist/mobile/ticket-29/SOURCE.sha256) · [Checksum](../../dist/mobile/ticket-29/SHA256SUMS) · [Panduan staging](../../docs/mobile-staging.md). Paket com.smartattendance.employee.staging versi 1.0.0+10, Android API 24 ke atas. Artefak lokal untuk USB dengan backend staging terkonfigurasi.

## Bukti dan keputusan yang masih dibutuhkan

- Privasi dan HR memeriksa pemberitahuan, bukti keputusan, penanganan penolakan, kebijakan retensi, penahanan dan penghapusan seluruh salinan. Verifikasi register memakai migrasi 0097 yang sudah tersedia. Tidak ada migrasi tambahan.
- Operasi menguji jalur tanpa kamera bersama supervisor di perangkat nyata, akses foto, pembersihan terjadwal, salinan cadangan dan pembatasan akses worker. Perangkat nyata dan penyimpanan eksternal belum diuji pada putaran ini.
- Pemilik risiko mengesahkan batas kesalahan dan ukuran sampel sebelum pengujian. Evaluator independen mengukur kinerja pada kondisi lapangan dan uji serangan presentasi. Lampirkan hanya laporan agregat yang disetujui.
- Tidak ada perubahan aktivasi produksi. Prasyarat persetujuan untuk [tiket 30](verification-30.md) tetap terbuka.
