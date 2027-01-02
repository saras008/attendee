# Fase 5 · Ringkasan dan pemenuhan shift

Basis lokal 86b6f0a dengan perubahan ruang kerja. Peninjau integrasi adalah koordinator Fase 5. Persetujuan pemilik dan penerapan produksi masih terbuka.

## 47 · Kesegaran dan penelusuran

Sebelumnya waktu sukses terbaru dari tiga permintaan menutupi sumber yang gagal dan antrean diperbarui setiap lima menit. [Ringkasan](<../../../frontend/src/app/(portal)/dashboard/page.tsx>) kini menampilkan waktu sukses kehadiran, antrean dan tren secara terpisah dengan interval 30, 60 dan 300 detik. SOS tetap memakai polling mandiri tiga detik dan dapat membunyikan peringatan singkat setelah operator mengaktifkannya di tab ini. Interval permintaan tidak menjamin batas latensi server atau peramban di latar belakang.

Kegagalan pertama menandai data tertunda. [Peringatan per bagian](<../../../frontend/src/app/(portal)/dashboard/section-freshness.tsx>) menghitung siklus gagal berurutan. Bila data awal kehadiran belum tersedia, antrean dan tren yang berhasil tetap tampil. Perubahan lingkup mengganti kunci permintaan dan membatalkan permintaan lama. Penolakan akses dari API menyembunyikan angka sebelumnya. Tautan rincian kehadiran mempertahankan organisasi, lokasi, layanan, tanggal dan status. Tautan cakupan dan kekurangan menuju bagian terkait pada halaman yang sama.

## 48 · Pemenuhan

[Perhitungan](../../../app/phase6/dashboard_summary.py) sebelumnya melewatkan shift tanpa target bila shift lain pada lokasi sama memiliki target. Fallback juga bisa mengisi lebih dari satu slot dengan petugas yang sama. Kini setiap pasangan layanan dan shift berjalan menggunakan target yang berlaku atau perkiraan dari jadwal. Pos spesifik mendapat prioritas sebelum slot generik. Satu orang hanya mengisi satu slot di lokasi. Izin dan catatan menunggu tinjauan tidak mengisi kebutuhan. BKO pengganti memakai slot asal, BKO tambahan menambah satu slot. Lihat [sumber roster](../../../app/phase6/summary_roster.py) dan [ADR 0002](../../../docs/adr/0002-denominator-pemenuhan-shift-berjalan.md).

Pengujian sintetis mencakup kebutuhan sepuluh dengan delapan hadir dan dua izin (80%), dua pengganti sah (100%), tujuan yang salah, tugas tambahan belum disetujui, campuran target dengan estimasi dan petugas ganda. Pembacaan tanggal historis memakai hasil final dan tidak memerlukan penghitung BKO shift berjalan.

## Verifikasi dan pemulihan

- [Tes web](<../../../frontend/src/app/(portal)/dashboard/page.test.tsx>) memeriksa dua kegagalan kehadiran saat tren berhasil, pemulihan, penolakan akses, serta perubahan lokasi saat permintaan belum selesai. [Tes SOS](<../../../frontend/src/app/(portal)/dashboard/sos-signal.test.tsx>) memakai jam dan audio sintetis.
- [Tes per slot](../../../tests/test_phase5_coverage.py), [tes lintas tengah malam](../../../tests/test_dashboard_summary_round1.py) dan [regresi tujuan](../../../tests/test_dashboard_summary_round7.py) memakai data sintetis. Pengujian integrasi memakai PostgreSQL/PostGIS sementara melalui scripts/test-isolated.sh.
- Jika hasil menyimpang, pulihkan versi web dan API yang sesuai. Pertahankan peringatan SOS dan data kasus, notifikasi, serta ringkasan. Perubahan 47 dan 48 tidak memerlukan tabel baru. Verifikasi latensi serta izin operator di staging sebelum aktivasi.

## Pemeriksaan integrasi Fase 5

Empat jalur paralel mencakup Ringkasan, [kasus](49-case.md), [notifikasi](notifikasi-50-51.md) serta [peta dan ringkasan shift](peta-ringkasan-52-53.md). Seluruh tiket 47–53 telah lulus lokal. Rilis tetap ditahan.

- Rangkaian gabungan 34 tes lulus pada PostgreSQL 16 dengan PostGIS sementara. Menggunakan scripts/test-isolated.sh dengan image lokal native attendance-capacity-postgis:16 untuk regresi dashboard round1, round2, round3, round7, isolasi dashboard, siklus SOS, perhitungan slot, BKO, kasus, notifikasi dan ringkasan shift. Tes notifikasi tambahan dicatat terpisah pada bukti 50–51.
- 29 tes web lulus untuk dashboard, operations-cases dan OperationsNotifications. Pemeriksaan tipe dan ESLint berkas terkait lulus.
- 22 tes konfigurasi Compose cluster dan produksi lulus. Seluruh tabel model tercakup dalam inventaris [hak akses database](../../../app/security/database_roles.py). Uji basis data kosong melewati upgrade ke 0119, downgrade ke 0116 dan upgrade lagi ke 0119.
- Sebelum pilot, jalankan migrasi 0117–0119, sesuaikan hak API dan worker pada primary, pastikan replikasi menyusul lalu perbarui API, web serta worker notifikasi. Pertahankan tabel bila telah berisi riwayat. Uji ulang pergantian shift massal, waktu eskalasi, beban 1.000 concurrent dan failover. Jalur eksternal membutuhkan persetujuan dan konfigurasi terpisah.
