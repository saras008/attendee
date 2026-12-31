# Fase 4 · Matriks, kalender, rotasi dan simulasi

31 Desember 2026 · Basis 0bab090 dengan perubahan lokal. Empat jalur pengerjaan menggunakan data sintetis. Pilot dan produksi ditahan. Profil 03 tetap usulan.

## 38 · Matriks dan publikasi

[Pengujian draf](../../../tests/test_matrix_drafts.py) · [Pengujian publikasi](../../../tests/test_matrix_publication.py) · [Pembacaan versi terbit](../../../tests/test_published_shift_slots.py) · [Migrasi](../../../migrations/versions/0110_daily_shifts.py) · [Web](<../../../frontend/src/app/(portal)/schedules/page.test.tsx>) · [Flutter](../../../mobile/test/features/home/published_shift_test.dart)

Matriks sebelumnya hanya menyimpan satu template per tanggal. Signals memisahkan daftar shift, OFF eksplisit, pengosongan dan jenis izin. Attendance melindungi keputusan HR dan penerbitan per tim. Shifts menambahkan kontrol web dan menguji cakupan saat filter aktif. Koordinator menghubungkan slot terbit ke layanan mandiri, ringkasan, pembacaan jadwal dan penguncian template.

Maksimal delapan template berbeda dalam satu sel draf. Shift pertama mempertahankan kontrak lama. Klien baru membaca jendela tambahan. Template harus milik lokasi dan tidak bertumpang tindih. Identitas operasional dan absensi per penugasan tetap mengikuti roster dan tiket 28. Mengisi matriks tidak membuat bukti absensi atau menerbitkan penugasan ke pos secara otomatis. Tanggal pengujian revisi dipindah ke Juni 2037 agar berbeda dari uji jadwal berjalan. Pengujian web menggunakan API simulasi, Flutter menggunakan data lokal. Uji perangkat fisik belum dilakukan.

Migrasi 0110 mengikuti migrasi notifikasi 0109 yang juga ada di ruang kerja. Data lama memperoleh daftar kosong. Uji naik, turun, naik ulang memeriksa OFF dan penolakan downgrade bila ada shift tambahan. Jika terjadi regresi, hentikan publikasi, pertahankan versi terbit, draf dan audit, lalu pulihkan aplikasi yang kompatibel. Jangan membuang slot tambahan untuk memaksa downgrade.

## 39 · Kalender

[Operasi per kelompok](../../../app/schedules/matrix_batch_api.py) · [Uji lintas minggu dan tim](../../../tests/test_matrix_batch.py) · [Kalender](<../../../frontend/src/app/(portal)/schedules/calendar-grid.tsx>) · [Riwayat sunting](<../../../frontend/src/app/(portal)/schedules/use-calendar-edits.ts>)

Sebelumnya suntingan berlaku per sel. Kalender harian, mingguan dan bulanan mendukung seleksi, seret, salin, tempel, batalkan dan ulangi. Server memeriksa setiap versi minggu, personel, template dan bentrok sebelum menyimpan satu transaksi. Satu permintaan mencakup maksimal enam minggu dan 5.000 sel. Riwayat batalkan dan ulangi berlaku di sesi penyuntingan. Setelah konflik versi, muat ulang dan periksa kembali pilihan. Cakupan pos dan area memakai penugasan roster yang sesuai. Hitungan kebutuhan mencakup seluruh tim yang berwenang, termasuk baris di halaman lain.

Uji tempel lintas minggu memulihkan isi dan jam draf tanpa mengganti jadwal terbit. Uji dua tim di lokasi yang sama membandingkan kebutuhan pos Security dan area Cleaning, termasuk penolakan lintas layanan. Hentikan sunting massal bila hitungan menyimpang. Pertahankan riwayat audit dan gunakan versi terbaru untuk koreksi.

## 40 · Rotasi dan batas kerja

[Aturan bersama](../../../app/schedules/services/duty_constraints.py) · [Rotasi](../../../app/schedules/rotation_api.py) · [Uji aturan](../../../tests/test_matrix_rotation.py) · [Uji tampilan](<../../../frontend/src/app/(portal)/schedules/rotation-planner.test.tsx>)

Enam pola dan siklus kustom hingga 56 hari memakai tanggal acuan. Setiap penerapan mengisi satu minggu bagi maksimal 500 personel. Sistem melewati sel terisi, OFF, hari libur perusahaan dan izin disetujui. Versi draf, jumlah sel dan sidik pratinjau diperiksa sebelum penyimpanan. Ulangi pratinjau setelah perubahan.

Sebelumnya pemeriksaan bentrok belum mencakup seluruh aturan perjalanan dan kompetensi. Validasi menghitung menit kerja setelah istirahat per tanggal tugas. Jeda minimum berlaku antartanggal tugas, ditambah perjalanan bila lokasi berbeda. Nilai awal keduanya nol dan batas harian awal 1.440 menit. HR perlu mengesahkan parameter lokasi sebelum pilot. Nilai awal hanya menjaga kompatibilitas. Pemeriksaan meliputi akhir siklus malam, penempatan yang akan berubah dan sertifikasi saat publikasi. Uji gabungan menolak 600 menit pada batas 599, menerima tepat 600 dan menguji ulang saat kebijakan berubah. Jika terjadi regresi, hentikan penerapan dan publikasi, periksa kebijakan serta pulihkan draf dari riwayat dengan persetujuan baru.

## 41 · Simulasi tanpa penyimpanan

[API](../../../app/schedules/simulation_api.py) · [Perhitungan](../../../app/schedules/services/simulation.py) · [Perbandingan web](<../../../frontend/src/app/(portal)/schedules/simulation-panel.tsx>) · [Uji persetujuan dan lingkup](../../../tests/test_matrix_simulation.py)

Sebelumnya pengisian otomatis belum membandingkan strategi. Kedua skenario mempertahankan tugas tetap dan OFF. Preferensi mengutamakan pilihan shift dan hari libur, pemerataan mempertimbangkan kelebihan jam, malam, akhir pekan dan beban mingguan. Algoritme memilih bertahap per tanggal dan target sehingga tidak menjamin susunan optimal global. Kebutuhan pos atau area masuk dalam minimum layanan untuk shift yang sama. Contohnya dua tempat di pos dan minimum tiga orang di lokasi menyisakan satu kebutuhan umum. Kandidat yang gagal pemeriksaan wajib tidak ditawarkan sebagai alternatif. Hari libur perusahaan dilewati saat membuat usulan.

Server memeriksa tim dan versi minggu. Simulasi berlaku untuk seluruh lingkup yang diizinkan. Tarif dan preferensi hanya dipakai dalam permintaan. Estimasi memakai kelebihan menit terhadap batas mingguan dikalikan tarif per jam lalu dibagi 60. Tarif opsional hanya untuk HR berwenang atau super admin. Tanpa batas mingguan tidak ada proyeksi biaya. BKO menghitung penugasan yang sudah ada dan konflik menghitung pemeriksaan kandidat yang ditolak. Biaya belum mencakup aturan penggajian aktual. Tidak ada publikasi, penyimpanan draf atau penugasan otomatis. Jika perkiraan menyimpang, abaikan hasil dan tinjau ulang target, roster serta kebijakan sebelum memakai simulasi lagi.

## Verifikasi teknis

Peninjauan teknis oleh koordinator dengan agen Attendance, Signals dan Shifts. Belum ada pengesahan pemilik proses. Uji backend memakai scripts/test-isolated.sh dengan PostgreSQL dan PostGIS sementara. Jumlah per putaran di bawah mencakup pengulangan.

- Matriks dan template awal lulus 20 uji. Regresi pembacaan slot, patroli dan layanan mandiri lulus 5 uji. Alur Cleaning juga lulus uji ulang.
- Gabungan test_published_shift_slots, test_matrix_batch, test_matrix_drafts, test_matrix_publication dan test_shift_matrix_api lulus 15 uji. Uji ulang rotasi dan kalender lulus 4 uji termasuk batas tanggal dan lintas minggu.
- Web lulus 283 uji Vitest termasuk 24 uji jadwal. TypeScript dan ESLint direktori schedules lulus. Flutter offline lulus 14 uji published_shift dan dashboard_screen.
- Ruff modul terkait, pemeriksaan spasi Git utama dan mobile serta pemeriksaan satu kepala migrasi 0110 lulus. Belum ada uji beban lokasi besar, uji browser terhubung API nyata atau penerapan ke server.
- Putaran akhir lulus 3 uji PostGIS untuk simulasi, target gabungan layanan dan pos atau area, batas akses dan keutuhan versi terbit. Dua peringatan penghentian dukungan API Python tercatat.
