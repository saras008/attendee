# Gelombang 16 · Audit deployment dan login 2FA

**Tahan rilis.** Pada 2 Januari 2027 WIB, pemeriksaan lokal memakai basis API 86b6f0a dan mobile 26d28ea dengan perubahan lokal. Keduanya belum bersih sehingga tidak memenuhi syarat checkout rilis. Belum ada pengesahan kandidat untuk pilot atau produksi pada [checklist](production-checklist.md). Tidak ada perintah initialize atau release yang dijalankan pada server.

## Hasil pemeriksaan

| Pemeriksaan | Bukti |
|---|---|
| Identitas dan konfigurasi | 12 tes identitas dan bukti backup serta 15 tes Compose lulus tanpa kasus dilewati. Compose hanya merender konfigurasi sintetis. |
| Bukti CI dan bootstrap | 9 tes lulus di PostGIS sekali pakai. Peluncur terisolasi kini menyalin workflow CI yang diperlukan oleh tes pengikatan persetujuan. |
| Login awal dan pemulihan | 1 tes Chromium virtual lulus dalam 16,09 detik pada dua kontainer PostGIS lokal dengan migrasi 0128_sick_receipt. Waktu dari persiapan pemulihan sampai profil kembali terbuka sebesar 4,394 detik di target yang sudah berjalan. |
| Status peluncuran | Bukti lokal tidak mengesahkan kesiapan DNS, TLS, proxy publik, BFF aktual, autentikator fisik, backup lintas host atau target RPO dan RTO menyeluruh. |

[Pemeriksa konfigurasi](../../scripts/production_compose.py) kini mewajibkan origin independen pada initialize dan release. Gunakan `--expected-origin https://attendance.griyaresikmandiri.com` sesuai [panduan](../../docs/PRODUCTION_DEPLOYMENT.md). Untuk check opsi tetap dapat dihilangkan jika hanya mengecek konsistensi internal. CLI juga menolak objek Git biasa yang menyamar sebagai revisi submodul mobile. Rilis resmi memerlukan revisi bersih yang disetujui dan bukti CI cocok. Jangan mengubah tanda terima untuk menyesuaikan checkout.

## Pengulangan lokal

```sh
bash scripts/mobile-regression.sh deployment
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh tests/test_release_review.py tests/test_bootstrap_login.py --show-capture=no --tb=short
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --passkey-restore https://attendance.griyaresikmandiri.com
```

Login virtual memakai origin yang dicegat lokal dan header BFF simulasi, mengikuti [prosedur sebelumnya](deploy-wave14.md). Browser tidak menghubungi domain publik. Ada peringatan deprekasi TestClient dan kebijakan event loop. Jangan menyimpulkan login publik pasti berhasil dari uji ini. Setelah DNS dan sertifikat aktif, periksa alur nyata melalui Caddy dan web dari jaringan eksternal, termasuk pendaftaran, login ulang dan penolakan tantangan lama. Jaga jalur masuk tertutup bagi pengguna umum sampai pemeriksaan disahkan.
