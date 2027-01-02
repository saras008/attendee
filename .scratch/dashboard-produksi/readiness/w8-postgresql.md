# Gelombang 8 · PostgreSQL dan riwayat saya

Jalur permintaan riwayat pribadi memeriksa pengguna dan sesi seperti sebelumnya. Sesudah autentikasi, konteks izin dan pengayaan riwayat memakai anggaran empat perintah SQL untuk satu halaman terisi tanpa penugasan roster.

1. Peran, organisasi dan kantor pegawai dibaca melalui UNION ALL dalam satu snapshot. Pemeriksaan peran lintas organisasi tetap terpisah dari organisasi utama. Tidak ada cache lintas permintaan.
2. Halaman berisi riwayat, proyeksi nama dan nomor pegawai, serta jumlah seluruh baris yang diizinkan melalui subkueri skalar. Halaman kosong sesudah halaman pertama memakai hitungan tambahan agar total tetap akurat.
3. Kode pengecualian tetap diperiksa untuk organisasi dan pegawai terkait.
4. Keterangan kantor, organisasi, shift, percobaan geofence terbaru dan keputusan terbaru dimuat sekaligus. Dua subkueri LATERAL memakai ID catatan, organisasi dan lingkup pegawai untuk percobaan, dengan batas satu baris masing-masing. Data tambahan ditolak bila identitas organisasi, kantor, pegawai atau shift bergeser setelah halaman dibaca.

Rincian pos untuk penugasan roster memakai satu kueri terpisah bila diperlukan. Jumlah empat perintah tidak mencakup autentikasi maupun audit. Hak akses, pembatasan organisasi, RLS, dan skema database tetap berlaku. Tidak ada indeks atau migrasi baru. Sebelum menambah indeks, ukur rencana PostgreSQL pada data representatif di staging dan periksa jumlah baris yang dipindai per penugasan.

Uji terarah memakai `bash scripts/test-isolated.sh tests/test_capacity_sql.py tests/test_dashboard_isolation.py tests/test_attendance_api.py::test_checkout_geofence_rejection_and_review_preserve_confirmed_check_in tests/test_attendance_api.py::test_enrolled_employee_checks_in_without_biometric_when_feature_disabled tests/test_client_portal.py::test_client_totals_ignore_detail_cap_and_refresh_on_revocation`. Gunakan hanya database sementara milik peluncur. Uji fixture ORM tidak membuktikan perilaku kebijakan RLS pada login produksi.

Tujuh uji terarah pada database sementara lulus sebelum penambahan pemeriksaan identitas ulang untuk rincian. Kueri inti berhasil dikompilasi dengan dialek PostgreSQL. Ruff pada pengujian baru serta pemeriksaan nama dan impor yang dipakai oleh berkas aplikasi terkait lulus. Verifikasi ulang anggaran kueri setelah pemeriksaan identitas dikoordinasikan oleh pelaksana benchmark.

Pengulangan akhir sesudah pemeriksaan identitas ulang lulus 7/7 dalam 57,61 detik. Peluncur database sementara keluar dengan kode nol.
