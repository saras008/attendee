# Fase 6 · Cleaning 61–64

Basis 86b6f0a dan perubahan lokal. Data sintetis di PostgreSQL/PostGIS sementara, web jsdom dan Flutter lokal. Peninjauan operasional dan persetujuan produksi masih terbuka.

| Tiket | Perilaku yang diuji |
| --- | --- |
| 61 | Dua petugas berbagi paket dan mengirim ulang langkah masing-masing. Pelaksanaan kedua mempertahankan dua anggota dan progres kosong. Pembagian ulang dengan kunci sama aman. Petugas biasa ditolak. Regresi shift malam dan pratinjau 22.00–06.00 lulus. |
| 62 | Bobot salah ditolak, versi lama konflik. Gagal langkah kritis bernilai satu memaksa pekerjaan ulang pada nilai 99. Keputusan pertama tetap ada setelah inspeksi ulang bernilai 100. |
| 63 | Petugas tanpa hak pengelola ditolak. Pengurangan 7 dari 10 tetap bersaldo 3 setelah dicoba ulang dan memicu peringatan. Kunci yang isinya diganti serta saldo negatif ditolak. Peralatan melewati rusak, perawatan dan penggantian. |
| 64 | Kamera simulasi menolak label berbeda. Server menolak tanpa QR, label area lain, alasan rusak tanpa foto dan label yang dirotasi. Kiriman identik yang sudah diterima direkonsiliasi setelah rotasi. Token penerbitan tidak muncul pada daftar tugas. |

## Verifikasi lokal

- Lewat scripts/test-isolated.sh dengan citra lokal attendance-capacity-postgis:16, tests/test_cleaning_services.py, tests/test_cleaning_area_assignments_api.py dan tests/test_cleaning_schemas.py lulus 17 uji dengan dua peringatan.
- Di frontend, npm test untuk src/app/(portal)/cleaning/areas lulus 13 uji termasuk pratinjau, bobot dan peringatan stok. ESLint area dan npm run typecheck lulus.
- Di mobile, flutter test --no-pub test/features/cleaning/cleaning_screen_test.dart test/core/sync/recovery_test.dart lulus 18 uji. Analisis Dart modul dan tes layar lulus. Pemulihan antrean dan pemindaian diuji terpisah.

## Persiapan dan batas

Ikuti [panduan](../../../docs/kebersihan.md). Migrasi 0121 dan izin API diperlukan sebelum mengaktifkan fitur. Jika bermasalah, hentikan pembagian dan penerbitan baru. Pertahankan basis data, bukti dan antrean. Downgrade menolak menghapus persediaan, seri, rubrik atau kebijakan QR yang masih digunakan.

Tiket 64 belum lulus UAT. Tidak ada Android/iOS fisik terhubung. Sebelum aktivasi, uji kamera nyata, label area lain, penolakan izin, QR rusak dengan kedua foto, lalu kirim dalam mode pesawat dan sambungkan ulang. Pastikan satu aktivitas untuk setiap kunci pada server. Periksa perangkat dua anggota saat pergantian hari. Belum ada pengujian langsung di produksi.
