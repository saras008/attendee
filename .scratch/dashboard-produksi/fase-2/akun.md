# 20 · Validasi akun individual dan massal

31 Desember 2026 · Salinan kerja 0bab090 · Verifikasi lokal Codex dengan data sintetis. [Tiket](../issues/20-account.md) · [Identitas](identitas.md) · [Penempatan](penempatan.md)

## Hasil pemeriksaan

Sebelumnya jalur massal memeriksa penempatan Danru dan Korlap secara khusus. Jalur individual hanya mencocokkan organisasi lokasi. Jalur admin memiliki pemeriksaan tersendiri. [Layanan akun](../../../app/services/employee_account_service.py) dan [layanan admin](../../../app/phase6/services.py) kini memeriksa kelayakan profil serta cakupan lokasi saat membuat akun terkait karyawan.

| Kondisi | Hasil |
|---|---|
| Profil tidak aktif atau berhenti, organisasi tidak aktif, lokasi utama sudah tidak aktif | Tolak pembuatan dan aktivasi ulang akun yang tertaut. Penonaktifan untuk mencabut akses tetap tersedia. |
| Peran memerlukan lokasi | Danru dan Korlap memerlukan lokasi aktif yang ditugaskan kepada karyawan. Pemberian lokasi lain harus sesuai organisasi dan ketentuan peran. |
| Tidak memiliki lokasi utama | Peran tanpa persyaratan lokasi tetap dapat dibuat. Kesiapan bekerja diperiksa terpisah. |
| Identitas sudah tertaut atau email sudah dipakai | Pembuatan individual menolak konflik. Batch melewati profil tertaut, menolak email duplikat dan tidak menerbitkan ulang kata sandi. |
| Lokasi berubah setelah pratinjau | Validasi diulang saat penyimpanan. Hasil pratinjau tidak memberikan hak membuat akun. |

Perubahan ini tidak mengganti faktor MFA, kebijakan peramban, perangkat, atau persetujuan operasi sensitif. Tidak ada migrasi atau komponen UI baru khusus akun. [Uji kesetaraan](../../../tests/test_account_eligibility.py) mencakup profil dan lokasi yang sama melalui tiga jalur. Data uji pembantu untuk Danru dan Korlap kini menyertakan penempatan lokasi yang diminta.

## Uji ulang dan pemulihan

```sh
scripts/test-isolated.sh tests/test_account_eligibility.py tests/test_accounts.py tests/test_auth_placement.py tests/test_web_security.py::test_monitor_respects_absolute_expiry tests/test_employees.py::test_termination_revokes_all_sessions_and_requires_explicit_reactivation tests/test_tenant_isolation.py
```

Jalankan UAT dengan MFA dan konfigurasi organisasi pilot sebelum aktivasi. Bila terjadi ketidaksesuaian, tahan pembuatan akun, periksa audit dan tautan profil, lalu ulangi hanya baris gagal. Jangan membuat akun pengganti untuk profil yang sudah tertaut.

24 uji backend lulus pada PostGIS terisolasi, termasuk isolasi organisasi dan kedaluwarsa sesi.
