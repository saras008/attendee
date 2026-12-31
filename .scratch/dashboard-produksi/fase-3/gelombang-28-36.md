# Fase 3 · Verifikasi lokal empat agen

31 Desember 2026 · Basis 0bab090 dan perubahan lokal. Koordinator meninjau integrasi. Attendance menangani keputusan dan kebijakan, Shifts menangani web, Signals menangani mutasi serta cuti. Koordinator menangani matriks server, kronologi, antrean dan pengujian gabungan. Belum ada pengesahan produksi atau peninjauan oleh pemilik kewenangan.

## 28 · Identitas penugasan

Setelah [putaran pertama](penugasan-28.md), matriks mengelompokkan hasil per orang sebelum membagi halaman. Batas satu orang tetap menyertakan kedua shift. Mutasi pada pergantian bulan WIB dan WIT ditahan selama shift terbuka. Setelah pulang dan pratinjau ulang, lokasi, tanggal awal dan penugasan lama tetap sama. Dua sesi yang memuat status tertunda semula bisa menulis dua keputusan. Server kini membaca ulang baris setelah menguncinya. Keputusan kedua mendapat konflik 409 dan audit hanya satu. Uji ini mencakup dua sesi bersamaan, belum mencakup klien lama setelah kasus dibuka kembali.

[Keputusan](../../../tests/test_duty_decisions.py) · [Mutasi](../../../tests/test_duty_transfer.py) · [Identitas](../../../tests/test_duty_identity.py) · [Ringkasan](../../../tests/test_summary_duty_identity.py)

## 29 · Kebijakan efektif

Aturan darurat hanya memperpanjang batas akhir masuk atau pulang pada jendela tetap kebijakan berversi di satu lokasi. Batas implementasi lokal 1–120 menit tambahan, total maksimal 1.440 menit, masa berlaku maksimal 24 jam. Pengaju dan penyetuju berbeda. Dua persetujuan bersamaan menghasilkan 200 dan 409. Setelah waktu akhir, aturan berhenti otomatis. Audit merujuk aturan awal dan aturan darurat. Pemeriksaan GPS, perangkat serta biometrik tetap berlaku. Notifikasi hanya masuk antrean internal.

[Uji shift malam dan izin](../../../tests/test_effective_duty_policy.py) · [Migrasi](../../../migrations/versions/0106_emergency_policy.py) · [Formulir](<../../../frontend/src/app/(portal)/attendance-policies/emergency-policies.tsx>)

## 30 · Kehadiran

Matriks bulanan dan daftar mendukung filter, zona lokasi serta detail dua penugasan. Pilihan kolom tersimpan per akun. Kronologi membatasi atribut kejadian dan koreksi. Bukti mengikuti hak akses dan ekspor melalui Rekap. Hari kosong tidak menyiratkan alpa. Pembacaan daftar dan detail sebelumnya menganggap semua auditor berwenang lintas lokasi. Regresi memeriksa lokasi lain dan akses langsung.

[Daftar, matriks dan detail](../../../tests/test_duty_records_api.py) · [Uji web](<../../../frontend/src/app/(portal)/attendance/live/page.test.tsx>)

## 34 · Pemulihan sinkronisasi

Server membedakan izin luring terbuka, catatan menunggu keputusan dan kasus lewat batas. Izin terbuka belum membuktikan ada rekaman di perangkat. Pengiriman ulang menggunakan pengajuan yang sama dari perangkat asal. Batas efektif mengikuti kebijakan hingga 24 jam. Bukti terlambat yang lolos pemeriksaan tanda tangan masuk pemeriksaan manual sekali per izin. Tanpa penugasan, HR harus memeriksa terlebih dahulu. Jika ada penugasan, saksi mengonfirmasi identitas, alasan dan bukti sebelum tinjauan HR independen. Pengulangan tidak menghasilkan catatan kedua. Kronologi tidak memuat bukti mentah.

[Antrean](../../../app/attendance/services/sync_queue.py) · [Uji pengiriman](../../../tests/test_attendance_continuity.py) · [Uji web](<../../../frontend/src/app/(portal)/attendance/live/sync-queue.test.tsx>)

## 36 · Izin dan cuti

Pada pergantian tahun di Jayapura, tahun saldo sebelumnya masih mengikuti zona lain. Server memakai zona lokasi utama aktif saat permintaan atau zona organisasi bila tidak ada. Tidak ada rekonstruksi zona historis. Uji mencakup pembatalan, pengembalian kuota per tahun dan kebutuhan personel yang tetap. Setelah toleransi ringkasan 60 menit, izin atau sinkronisasi yang masih terbuka menunda alpa hanya pada penugasan terkait.

[Uji dua zona dan dua penugasan](../../../tests/test_leave_periods.py) · [Ringkasan](../../../app/phase6/summary_roster.py)

## Verifikasi dan pemulihan

Gunakan data sintetis dengan `scripts/test-isolated.sh` pada PostGIS sementara. Skema berubah hanya untuk 29. Uji naik ke 0106, turun ke 0105_support, naik ulang dan bootstrap lulus di basis sementara. Web memakai Vitest dengan API simulasi. Uji perangkat fisik hingga dashboard dan pengiriman eksternal belum dilakukan.

Jika terjadi regresi, hentikan pengajuan dan keputusan baru pada alur terkait. Simpan antrean, audit dan referensi kebijakan. Kembalikan pasangan aplikasi dan web yang kompatibel, lalu cocokkan penugasan dan saldo sebelum membuka akses. Jangan turunkan skema berisi riwayat atau mengulang kiriman secara massal. Pilot dan produksi ditahan. Profil 03 tetap usulan.

Web lokal dengan `npm run typecheck` dan `npm test` lulus 251 uji. ESLint di Kehadiran dan Kebijakan mencatat satu peringatan lama untuk `_reviewNow` di editor. Uji ulang terisolasi `tests/test_duty_records_api.py` setelah pembatasan auditor lulus 1 dari 1. Paket keputusan, kebijakan, kontinuitas, identitas dan runtime lulus 22 dari 22. Uji ringkasan dua zona dan cuti lulus 8 dari 8. Paket pengujian saling tumpang tindih.

Paket gabungan lulus 48 dari 48 dalam 406,86 detik dengan 46 peringatan termasuk deprekasi SQLAlchemy. Ulangi dari akar repositori dengan Docker lokal. Uji auditor tambahan di atas dijalankan terpisah setelah salinan paket gabungan dibuat.

```sh
scripts/test-isolated.sh tests/test_duty_decisions.py tests/test_duty_identity.py tests/test_duty_records_api.py tests/test_duty_transfer.py tests/test_summary_duty_identity.py tests/test_attendance_continuity.py tests/test_leave_periods.py tests/test_effective_duty_policy.py tests/test_policy_runtime.py tests/test_attendance_recovery.py tests/test_leave_api.py tests/test_policy_portal.py
```
