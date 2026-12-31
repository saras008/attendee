# Fase 3 · Pengecualian, koreksi dan penutupan

31 Desember 2026 · Basis 0bab090 dengan perubahan lokal. Empat jalur memakai data sintetis dan basis PostGIS sementara. Agent Signals menangani pengelompokan di server, Attendance menangani keputusan dan koreksi, Shifts menangani antrean web. Koordinator menghubungkan API, menambahkan panel pola dan menguji alur lintas antarmuka.

## 31 · Pemeriksaan per lokasi

[Pola di server](../../../app/attendance/exception_patterns.py) · [Uji kondisi](../../../tests/test_exception_patterns.py) · [Panel web](<../../../frontend/src/app/(portal)/attendance/live/exception-patterns.tsx>)

Di Kehadiran, buka Pola pengecualian. Pilih tanggal, tujuh atau tiga puluh hari hingga tanggal terpilih, atau bulan pada matriks. Panel menggunakan lokasi dan layanan yang dipilih dalam organisasi aktif. Ambang 2–100 berlaku selama pemeriksaan, dengan nilai awal 3. Ambang personel menghitung kejadian per orang. Ambang lokasi menghitung orang berbeda dalam satu kategori. Kategori risiko dan urgensi terpisah. Gangguan GPS bersama mengarah ke pemeriksaan perangkat, jaringan dan konfigurasi tanpa tindakan disiplin. Tidak ada pengiriman pengingat eksternal.

## 32 · Keputusan dan koreksi

[Antrean](../../../app/attendance/time_correction_api.py) · [Aturan waktu](../../../app/attendance/services/time_corrections.py) · [Regresi lintas antarmuka](../../../tests/test_attendance_review_flow.py)

Tabel tetap hanya baca. Antrean web menggunakan layanan persetujuan yang sama dengan mobile. Pengaju tidak boleh memutuskan sendiri. Perubahan waktu tercatat memerlukan HR independen. Periksa nilai awal, usulan, alasan, bukti dan dampak. Peninjau dapat meminta kelengkapan. Versi usang menghasilkan konflik. Untuk kompatibilitas, klien lama dapat mengirim keputusan absensi tanpa token versi. Server tetap mengunci dan membaca ulang status.

Uji lintas antarmuka menggunakan API mobile untuk pulang kosong pada malam terakhir Februari. Antrean web menerima satu usulan, menolak versi usang, menerima keputusan sah, lalu menolak keputusan ulang. Peringatan pulang kosong hilang, tanggal awal dan 480 menit tetap sesuai. Ini bukan uji perangkat fisik.

**Temuan putaran pertama.** Sinyal GPS yang gagal sebelum catatan dibuat semula tidak terlihat. Server kini mencatat percobaan dari sesi terverifikasi tanpa menyimpan koordinat pada pengamatan. Uji pengiriman dua kali memastikan satu pengamatan dan sesi masih dapat digunakan. Pengingat pulang tetap memakai [fitur mobile](../../../mobile/lib/features/attendance/data/checkout_reminders.dart). Klik ganda pada formulir keputusan semula bisa mengirim dua permintaan. Kunci pengiriman di web melengkapi penguncian database. Aturan persetujuan darurat sempat menolak supervisor independen yang sah. Regresi memulihkan jalur tersebut sambil mempertahankan pembatasan HR untuk pemulihan manual. Kode risiko tinggi kini diperiksa terpisah dari pengelompokan tampilan. [Regresi keputusan](../../../tests/test_time_corrections.py) mencakup perubahan versi, HR dan konflik keputusan.

## 33 · Gangguan bersama

[Server](../../../app/attendance/bulk_review.py) · [Antarmuka](<../../../frontend/src/app/(portal)/attendance/live/bulk-review.tsx>) · [Uji batch](../../../tests/test_bulk_review.py)

Signals menambahkan pratinjau maksimal 150 pengajuan masuk di lokasi yang sama. Penanggung jawab mengikuti akun peninjau. Alasan, referensi bukti dan pilihan terikat pada pratinjau selama 15 menit. Perubahan memerlukan pratinjau baru. Server memeriksa ulang kelayakan saat eksekusi. Pengajuan pulang, kasus darurat, risiko tinggi, koreksi terbuka dan bukti yang perlu ditinjau sendiri tidak boleh diputuskan massal. Uji sintetis 150 menghasilkan 146 persetujuan dan empat kasus terpisah. Audit menyimpan hasil tiap pengajuan. Jika hasil meragukan, periksa status keputusan satu per satu sebelum mengulang.

## 35 · Klarifikasi personel

[Server](../../../app/attendance/clarification_api.py) · [Migrasi](../../../migrations/versions/0107_clarification.py) · [Uji server](../../../tests/test_attendance_clarifications.py) · [Layar mobile](../../../mobile/lib/features/attendance/presentation/clarifications_screen.dart) · [Uji Flutter](../../../mobile/test/features/attendance/clarifications_screen_test.dart)

Attendance dan Shifts menambahkan pengajuan melalui Riwayat Absensi, daftar bernomor, riwayat keputusan dan tinjauan HR. Konfigurasi lokal memakai 30 hari, dapat diatur 1–365 hari melalui `ATTENDANCE_CLARIFICATION_DAYS`. Pengajuan ulang perlu bukti baru. Bukti berupa keterangan atau referensi. Pada periode terkunci, pengajuan menyimpan rujukan edisi dan permintaan revisi. HR hanya dapat menyetujui setelah revisi resmi dibuka. Keputusan klarifikasi tidak menulis ulang jam atau dokumen final secara otomatis. Koreksi tetap mengikuti tiket 32. Flutter offline dengan API simulasi lulus 11 uji, analisis Dart tujuh berkas lulus.

## 37 · Pemeriksaan penutupan

[Selisih](../../../app/phase6/reconciliation.py) · [Edisi](../../../app/phase6/editions.py) · [Tagihan](../../../app/billing/service.py) · [Uji edisi](../../../tests/test_editions.py) · [Uji tautan](<../../../frontend/src/app/(portal)/reports/discrepancies.test.tsx>)

Koordinator menghubungkan validasi, persetujuan dan penguncian edisi ke pemeriksaan per lokasi dan tanggal bertugas. Lihat rincian pada pemeriksaan edisi. Tautan membuka catatan melalui API yang memeriksa hak akses. Jika tidak tersedia ID catatan, tautan membuka cakupan lokasi dan tanggal. Dokumen lama yang sudah terkunci hanya menggunakan snapshot lama.

- Rekap, payroll dan billing tertahan untuk waktu tidak lengkap, konflik izin atau penugasan, duplikasi, pemeriksaan bukti tertunda, sinkronisasi, klarifikasi dan koreksi terbuka.
- Lembur tertunda, BKO belum dipetakan atau belum dikonfirmasi dan selisih durasi menghambat payroll dan billing. Peringatan administratif tanpa tautan roster tidak otomatis menghambat, sedangkan dasar jadwal yang tidak jelas tetap menghambat rekap dan payroll.
- Pemeriksaan tagihan mengikuti cakupan per lokasi dari perhitungan yang ada. Label layanan pada tagihan belum memisahkan perhitungan per kontrak. Perubahan hasil setelah draf dibuat memerlukan draf baru. Pemeriksaan bukti mengikuti status tinjauan. Kelengkapan foto dan masa berlaku berkas tetap diperiksa pada alur khusus ekspor berfoto.

## Pengujian dan pemulihan

Uji server menggunakan `scripts/test-isolated.sh` pada PostGIS sementara. Web menggunakan API simulasi dan `npm test` dengan 265 uji lulus. TypeScript, ESLint pada area terkait dan pemeriksaan spasi lulus. Versi awal tiket 31–32 lulus 10 uji gabungan setelah perbaikan. Uji lintas antarmuka 37 memeriksa dua periode, penghapusan penghambat pulang setelah koreksi dan penolakan tagihan usang.

Jika terjadi regresi, tahan keputusan massal dan penutupan baru. Simpan riwayat klarifikasi, audit, versi asli dan setiap hasil batch. Pulihkan aplikasi dan web yang kompatibel. Jangan turunkan skema yang berisi bukti. Peninjau teknis lokal adalah koordinator. Perangkat fisik, integrasi langsung Flutter ke server dan pengesahan produksi masih di luar bukti ini.

Untuk mengulang pemeriksaan utama dari akar repositori, gunakan perintah berikut.

```sh
scripts/test-isolated.sh tests/test_time_corrections.py tests/test_attendance_review_flow.py tests/test_exception_patterns.py tests/test_attendance_continuity.py::test_emergency_grants_are_bound_to_organization_and_office tests/test_duty_records_api.py tests/test_editions.py tests/test_independent_review.py::test_billing_generator_cannot_decide_own_run tests/test_attendance_recovery.py tests/test_attendance_clarifications.py tests/test_bulk_review.py
(cd frontend && npm run typecheck && npm test)
(cd mobile && flutter test --no-pub test/features/attendance/clarifications_screen_test.dart test/features/attendance/attendance_history_screen_test.dart)
```

Hasil terfokus 33 mencakup dua uji backend dan lima uji web. Dua peninjau serentak menghasilkan satu keputusan. Penguncian periode sesudah pratinjau menghalangi eksekusi. Empat uji backend 35 mencakup migrasi 0107 naik, turun dan naik ulang, isolasi organisasi dengan peran nonpemilik, batas waktu tepat dan satu mikrodetik setelahnya, serta revisi resmi. Dua uji lintas modul tambahan membuktikan bahwa klarifikasi menahan draf kedua sampai keputusan HR tanpa membocorkan bukti, dan admin lokasi tidak melihat rincian payroll. Angka uji terfokus tumpang tindih dengan paket gabungan.

**Hasil gabungan** · 25 dari 25 uji backend lulus dalam 314,89 detik dengan 58 peringatan, termasuk deprekasi SQLAlchemy. Dua pemeriksaan tambahan untuk draf revisi dan akses payroll dijalankan terpisah setelah paket ini disalin. Semua 10 tiket Fase 3 memiliki bukti lokal. Tiket 38 dapat masuk triage Fase 4. Pilot dan produksi tetap ditahan.
