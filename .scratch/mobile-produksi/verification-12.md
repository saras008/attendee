# Monitoring Aplikasi Mobile per organisasi

31 Desember 2026 · Codex · backend 0bab090 dengan perubahan lokal. [Tiket 12](issues/12-monitoring.md), [konfigurasi](verification-19.md), [indikator pilot](verification-32.md).

## Cakupan

Di halaman Aplikasi Mobile, pilih organisasi pada panel Monitoring Aplikasi Mobile. Pilihan ini terpisah dari lingkup pengaturan. Tiga permintaan BFF independen memakai GET /api/v1/admin/mobile-config/health/{organization_id}/{source} dengan cache privat no-store. Server memeriksa admin organisasi tanpa batas kantor atau Super Admin, termasuk pemeriksaan organisasi yang belum dihapus. Laporan tidak memuat identitas petugas, foto, GPS, isi tiket atau alasan bebas. Tidak ada migrasi. Panel SOS tetap terpisah.

- devices · Instalasi pribadi terikat aktif dengan kontak autentikasi dalam 24 jam. Versi adalah metadata aplikasi. Format tak dikenali digabung. Sesi bebas crash belum diukur, menunggu integrasi yang disetujui pada tiket 11.
- attendance · Persentase peristiwa masuk dan pulang daring dan luring yang langsung diterima dari peristiwa yang tercatat di server selama 24 jam. Tanpa sampel atau hasil tidak terklasifikasi, persentase tidak tersedia. Status peninjauan awal dan penolakan dicatat per lokasi rekaman, tanpa menebak lokasi jika tidak tercatat. Hasil ini tidak mengukur transaksi yang belum sampai ke server dan tidak menggantikan indikator teknis tiket 32.
- sync · Batch gagal atau ditolak sebagian selama 24 jam termasuk penolakan bisnis. Jumlah dan usia tertua kasus absensi terlambat yang sudah dilaporkan, bertanda tangan dan masih terbuka dihitung sejak pembuatan kasus di server. Izin luring belum terpakai tidak membuktikan adanya antrean. Antrean lokal tetap tidak tersedia tanpa telemetri tersendiri. Tidak ada tindakan penghapusan, penerimaan atau retry pada panel ini.

Setiap panel menampilkan waktu pemeriksaan serta kontak atau peristiwa terakhir yang teramati dalam sampel. Panel sinkronisasi diperbarui tiap 30 detik, lainnya tiap 5 menit di tab aktif. Gangguan satu sumber menampilkan opsi coba lagi di panel tersebut. Jangan simpulkan perangkat offline dari laporan kosong. Jika perlu, sembunyikan komponen MobileHealth tanpa mengubah dasbor SOS.

## Uji lokal

```sh
scripts/test-isolated.sh tests/test_mobile_health.py
.venv/bin/ruff check app/api/v1/endpoints/mobile_config.py app/services/mobile_health.py tests/test_mobile_health.py
cd frontend
npm test -- src/components/settings/mobile-health.test.tsx
npx tsc --noEmit --incremental false
npx eslint src/components/settings/mobile-health.tsx src/components/settings/mobile-health.test.tsx 'src/app/(portal)/mobile-config/page.tsx'
```

Vitest 1/1 lulus untuk pergantian organisasi, satu sumber gagal, umur antrean, dan hasil kosong. TypeScript dan ESLint tanpa temuan. Masih diperlukan pemeriksaan beban, kesegaran dan pencocokan sumber staging termasuk data perangkat dan Crashlytics sebelum menganggap seluruh metrik tersedia.

Tes integrasi API 1/1 lulus di PostGIS sekali pakai dalam 39,69 detik dengan dua peringatan deprekasi alat tes. Uji awal menolak fixture biometrik dan geofence yang tidak valid, kemudian diperbaiki sesuai enumerasi. Regresi meliputi Super Admin, HR dan petugas, dua organisasi, satu instalasi bertanda tangan, batas 24 jam, versi, angka tidak tersedia, tanpa identitas petugas, penolakan akses lintas organisasi serta kegagalan satu sumber dengan respons 503 tanpa memutus panel lain. Ruff bersih.
