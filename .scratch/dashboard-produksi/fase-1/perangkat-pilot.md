# Tiket 13 · Jalur perangkat pilot

31 Desember 2026 · Salinan kerja 0bab090 beserta perubahan lokal. Uji otomatis oleh Codex dengan data sintetis dan PostGIS sementara. [Tiket](../issues/13-device.md) · [Runbook staging](../../../docs/mobile-staging.md) · [Pemeriksaan server](../../../app/core/device_sessions.py) · [Regresi baru](../../../tests/test_dashboard_pilot.py)

## Temuan dan perbaikan

Pada simulasi staging, lokasi utama dinonaktifkan setelah tantangan terbit. Server masih menyelesaikan registrasi dengan HTTP 200. Jadwal menguji ID lokasi tanpa memeriksa status lokasi dan organisasi. Sekarang pendaftaran, persetujuan pengganti dan aktivasi memerlukan organisasi dan kantor utama aktif yang tidak dihapus. Server mengunci baris status selama pemeriksaan transaksi. Perubahan status tidak menggeser tenggat akun lama. Perubahan jadwal atau mutasi kantor utama tetap harus ditinjau.

## Bukti

| Skenario | Hasil |
|---|---|
| Petugas baru | Templat sintetis yang sudah disetujui, verifikasi langsung simulasi, kunci instalasi dan kelompok yang berlaku menghasilkan sesi aktif. Tanpa templat, lanjutkan pendampingan HR sesuai ADR 0009. |
| Lokasi atau organisasi dinonaktifkan | Penyelesaian tantangan dan permintaan baru ditolak 403. Lokasi lain, waktu mulai mendatang atau jadwal dicabut juga ditolak. |
| Tantangan dan sesi | Tantangan kedaluwarsa ditolak 409. Sesudah transfer, akses lama, refresh yang sudah ditandatangani sebelum transfer dan pengulangan persetujuan ditolak 401. Kunci lama tidak dapat login ulang. |
| Pindah perangkat | Kunci perangkat lama menyetujui permintaan tertentu. Pengganti memperoleh akses setelah aktivasi. Instalasi lain tidak mewarisi persetujuan. |
| Perangkat hilang | Persetujuan ditolak jika kelompok dicabut. Super Admin menggunakan passkey simulasi dan alasan. Hanya pengganti yang diminta dapat aktif. Sesi web admin tetap berlaku. HR lintas organisasi ditolak dan verifikasi kedaluwarsa tidak diterima. |
| Pemberitahuan | Tanpa kontak terverifikasi registrasi ditolak ketika notifikasi wajib. Antrean penerima sintetis memuat registrasi, kehilangan dan penggantian. Tidak ada pengiriman eksternal. |
| Batas produksi | Kedua nama lingkungan prod dan production menolak registrasi dan pemulihan pengganti. Pengujian APK mencakup lingkup penerapan, pengulangan bukti dan pemeriksaan refresh. |
| Flutter | Klien simulasi menguji login lama, registrasi, aktivasi, transfer, pemulihan, kehilangan, pemeriksaan status, ketidakcocokan, pemulihan sesi dan rotasi token. |

Rangkaian awal 25 kasus backend lulus. Setelah temuan baru diperbaiki, 13 kasus lulus termasuk tujuh uji migrasi yang diulang. Seluruh 23 uji autentikasi Flutter dan pemeriksaan konfigurasi Compose staging lulus. CLI Flutter menggunakan cache SDK lokal. Peringatan dependensi pengujian Python masih ada. Tidak ada perubahan skema atau tampilan.

```sh
scripts/test-isolated.sh tests/test_device_migration.py tests/test_device_proofs.py tests/test_device_replacements.py tests/test_device_sessions.py tests/test_web_security.py::test_web_invalid_grant_ends_session tests/test_web_security.py::test_web_idle_absolute_and_global_logout
scripts/test-isolated.sh tests/test_dashboard_pilot.py tests/test_device_migration.py tests/test_apk_security.py::test_apk_rollout_scope_and_replay tests/test_apk_security.py::test_refresh_rechecks_policy_and_distinguishes_outage
python3 scripts/check-mobile-staging.py
cd mobile
flutter test --no-pub --reporter expanded test/features/auth
```

## Sebelum pilot nyata

Gunakan cakupan organisasi dan lokasi yang disetujui, verifikasi build Android staging pada perangkat fisik, uji kunci perangkat dan penerimaan pemberitahuan independen. Verifikasi jalur alternatif saat biometrik belum disahkan. Pengujian ini tidak menilai akurasi biometrik atau deteksi pemalsuan. [Tiket 14](../issues/14-bio.md) masih terbuka.

Jika terjadi masalah, hentikan perluasan, pendaftaran dan penggantian terdampak. Pertahankan sesi terverifikasi yang sah, status pencabutan dan pemeriksaan kunci. Jangan memulihkan login UUID bagi akun yang telah bermigrasi. Tinjau transisi 14 hari sebelum mengubah jadwal. Ikuti [ADR 0009](../../../docs/adr/0009-pendaftaran-dan-pemulihan-perangkat.md), [ADR 0012](../../../docs/adr/0012-migrasi-perangkat-dan-gangguan-layanan.md) dan [ADR 0024](../../../docs/adr/0024-autentikasi-dua-faktor-web.md).
