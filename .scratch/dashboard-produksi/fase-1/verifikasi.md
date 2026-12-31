# Fase 1 · Isolasi akses dan lingkungan

31 Desember 2026 · Salinan kerja berbasis 0bab090, termasuk perubahan lokal. Pengujian sintetis oleh Codex. Peninjauan manusia dan persetujuan rilis belum dilakukan.

- [Tiket 02](../issues/02-scope.md) dan [matriks hak akses](akses.md)
- [Tiket 88](../issues/88-env.md) dan [bukti gangguan staging lokal](lingkungan.md)
- [Runbook untuk mengulangi pemeriksaan](../../../docs/dashboard-staging.md)

## Urutan verifikasi

Uji awal gagal pada nilai dashboard.read untuk Employee dan pembacaan lokasi A2 oleh supervisor A1 dengan peran auditor di B. Pada uji lama akun tanpa peran masih diharapkan mendapat nama tersamarkan. Uji diperbarui untuk memeriksa penolakan 403 serta tetap memeriksa redaksi pada peran dashboard ketika hak membaca nama tidak tersedia.

Jalankan dari root. Setiap perintah pertama dan kedua membuat database baru. Perintah ketiga hanya memeriksa model Compose.

```bash
scripts/test-isolated.sh tests/test_dashboard_isolation.py tests/test_reports_api.py tests/test_phase6_api.py tests/test_client_portal.py tests/test_dashboard_summary_round3.py tests/test_health.py tests/test_disposable.py tests/test_config.py
scripts/test-isolated.sh tests/test_attendance_api.py::test_enrolled_employee_checks_in_without_biometric_when_feature_disabled tests/test_driver_offline.py::test_driver_sos tests/test_driver_reports.py tests/test_attendance_continuity.py tests/test_dashboard_summary_round1.py tests/test_dashboard_summary_round2.py tests/test_dashboard_summary_round7.py tests/test_tenant_isolation.py
python3 scripts/check-staging.py
```

## Hasil akhir

Sebanyak 92 uji lulus dalam dua kelompok terpisah. Kelompok pertama lulus 61/61 dengan empat peringatan. Kelompok kedua lulus 31/31 dengan 22 peringatan, termasuk regresi absensi, persetujuan darurat, sinkronisasi, SOS Driver dan batas tenant. Pemeriksa staging dan git diff --check untuk berkas terlacak terkait juga lulus. Hasil percobaan sebelumnya tidak dihitung ulang.

## Batas keputusan

Perubahan ini hanya mencakup dua tiket awal. Bukti lokal belum mengesahkan produksi. Ulangi pemeriksaan pada kandidat rilis dengan identitas runtime yang benar, termasuk RLS pada tiket 04 serta sesi dan passkey pada tiket 06. Temuan visual dan tampilan galat dari [Fase 0](../audit-01/verifikasi.md) tetap terbuka.
