# 28 · Putaran paralel pertama

**Pembaruan 31 Desember 2026** · [28, 29, 30, 34 dan 36 lulus lokal](gelombang-28-36.md). Tersisa 84 tiket lintas fase. Bagian berikut mencatat kondisi awal.

31 Desember 2026 · Basis 0bab090 dengan perubahan lokal · [Tiket](../issues/28-attendance.md) · [Pembagian agen](../pembagian-agen.md)

**Sebagian terverifikasi.** Pengujian memakai data sintetis, PostGIS sementara untuk backend dan API tiruan untuk tampilan. Skenario dibuktikan pada lapisan terpisah. Belum ada pengujian terpadu dari perangkat ke matriks.

| Jalur | Hasil |
|---|---|
| Attendance | [Uji masuk dan pulang](../../../tests/test_duty_identity.py) menghasilkan dua ID catatan dan dua ID penugasan untuk satu orang. Mengulang pengiriman pulang pertama sesudah masuk shift kedua mengembalikan ID pertama sebagai duplikat. Pulang pukul 06.00 mempertahankan tanggal awal. |
| Shifts | [Tabel](<../../../frontend/src/app/(portal)/attendance/live/attendance-table.tsx>) menampilkan tanggal bertugas dari server di bawah shift. [Panel detail](<../../../frontend/src/app/(portal)/attendance/live/attendance-detail-dialog.tsx>) menampilkan lokasi dan shift walaupun tidak ada tinjauan lokasi. [Regresi](<../../../frontend/src/app/(portal)/attendance/live/page.test.tsx>) mula-mula gagal, lalu lulus dengan dua baris dan permintaan detail untuk shift yang benar. |
| Signals | [Uji ringkasan](../../../tests/test_summary_duty_identity.py) memeriksa satu karyawan aktif, dua penugasan terisi dan tidak ada hitungan tambahan pada hari pulang. |
| Koordinator | [Uji API](../../../tests/test_duty_records_api.py) menguji dua catatan utama pada tanggal yang sama, pemisahan upaya ditolak per penugasan, hasil kosong di hari berikutnya, daftar kosong dan 404 untuk organisasi asing. |

Kode backend yang ada memenuhi skenario di atas. Perubahan aplikasi terbatas pada tampilan. Periksa mutasi efektif dan zona waktu lokasi, matriks dua shift serta konflik keputusan bersamaan atas versi lama sebelum menutup tiket. Jam pada tabel masih memakai zona bawaan. Bila perlu memulihkan tampilan, pulihkan hanya perubahan tabel dan panel detail. Tidak ada perubahan skema atau pemindahan catatan.

Pengulangan gabungan backend lulus 5 dari 5 dengan 16 peringatan dependensi. Enam uji Vitest halaman lulus. TypeScript, ESLint terfokus dan Ruff pada pengujian baru lulus.

```sh
scripts/test-isolated.sh tests/test_duty_identity.py tests/test_duty_records_api.py tests/test_summary_duty_identity.py tests/test_attendance_api.py::test_early_checkin_stays_active_across_midnight_until_checkout tests/test_policy_runtime.py::test_overnight_assignment_uses_frozen_position_rules
cd frontend
npm run typecheck
npm test -- 'src/app/(portal)/attendance/live'
```
