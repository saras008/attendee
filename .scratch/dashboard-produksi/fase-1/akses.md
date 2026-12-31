# Tiket 02 · Batas akses dashboard

[Pelacak](../implementation-progress.md) · [Tiket](../issues/02-scope.md) · [Uji langsung](../../../tests/test_dashboard_isolation.py) · [Uji laporan](../../../tests/test_reports_api.py)

## Matriks keputusan

Hasil berasal dari test_dashboard_action_matrix untuk sepuluh profil backend yang tersedia. Kolom Ubah memeriksa can_manage_employee pada lokasi yang diberi izin. Ekspor dan Detail memeriksa hak laporan kehadiran. Setiap operasi tetap memerlukan data dalam lingkup yang sah, dan ekspor dapat memerlukan autentikasi tambahan. Cakupan klien hanya agregat sesuai kontrak. Profil baru mengikuti tiket 03.

| Profil | Ringkasan internal | Ubah karyawan | Ekspor | Detail pribadi | Tata kelola |
|---|---|---|---|---|---|
| Super Admin | Ya | Ya | Ya | Ya | Ya |
| HR Admin | Ya | Ya | Ya | Ya | Tidak |
| Office Admin | Ya | Ya | Ya | Ya | Tidak |
| Supervisor | Ya | Tidak | Ya | Ya | Tidak |
| Auditor | Ya | Tidak | Ya | Ya | Tidak |
| BUJP Admin | Ya | Ya | Ya | Ya | Tidak |
| Danru | Ya | Ya | Tidak | Tidak | Tidak |
| Korlap | Ya | Ya | Tidak | Ya | Tidak |
| Client Viewer | Tidak | Tidak | Ya | Tidak | Tidak |
| Employee | Tidak | Tidak | Tidak | Tidak | Tidak |

## Kasus yang dibuktikan

1. Semula dashboard.read bernilai benar bagi Employee. Ringkasan dan dashboard lama kini menolak Employee serta akun tanpa peran dashboard. Redaksi nama tetap diuji terpisah saat izin nama dihilangkan.
2. Sebelum perbaikan, supervisor A1 dengan peran auditor di organisasi B mendapat HTTP 200 untuk lokasi A2. Setelah perbaikan, A1 dan B1 mengembalikan 200, sedangkan A2, B2 serta organisasi C ditolak. Percobaan mengubah B1 menghasilkan 403 dan baca ulang oleh admin membuktikan nama lokasi tetap. Pengujian mencakup URL langsung, laporan operasional, ekspor, dashboard lama dan daftar admin.
3. Pencabutan peran B langsung menolak permintaan berikutnya untuk B memakai token yang sama. A1 tetap tersedia sampai peran A dicabut. API memberi private, no-store untuk respons terautentikasi. BFF sudah menggunakan no-store. Penghapusan data lama yang sudah tergambar di tab terbuka belum diuji.
4. Klien Sekuriti dan Cleaning di lokasi sama hanya melihat layanan masing-masing. Saat klien ketiga mempunyai lokasi dan layanan sama, penugasan tanpa identitas klien tidak dapat diatribusikan. Portal, rekap, operasi serta ekspor CSV dan XLSX menolak kedua klien yang tumpang tindih dengan 403. Cleaning tetap tersedia. Hari historis dengan kontrak aktif yang tumpang tindih dikecualikan dari rekap dan operasi. [Uji Driver](../../../tests/test_driver_reports.py) memeriksa ID kontrak, agregat, bukti, PDF, XLSX dan pencabutan.

## Keputusan dan batas

Permintaan umum menggunakan pemberian peran organisasi asal. Dashboard dan laporan memilih pemberian organisasi lain hanya ketika organisasi diminta eksplisit dan haknya ada. Identitas karyawan serta penempatan asal tidak dibawa ke organisasi itu. Pemeriksaan Driver yang mencocokkan organisasi secara eksplisit tetap dapat membaca pemberian lintas organisasi. Pemberian lain tidak otomatis muncul di navigasi organisasi asal. Periksa kebutuhan lintas organisasi tiap modul saat UAT.

Keputusan menolak kontrak ambigu dapat membatasi klien sah sampai pemetaan kontraknya diperjelas. Tidak ada migrasi skema atau aktivasi RLS. Jika ada kebocoran, tahan aktivasi modul, cabut pemberian bermasalah, periksa audit dan ulangi kasus dengan data sintetis. Jangan kembalikan penggabungan hak lama.
