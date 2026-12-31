# 11 · Verifikasi pembersihan

31 Desember 2026 · 0bab090 dengan perubahan lokal · Codex · [Tiket](../issues/11-prune.md) · [Draf kebijakan](retensi.md) · [Register](permintaan-privasi.md)

## Hasil dan batas

Sebelumnya tujuan S3 tanpa bucket dapat melewati penghapusan objek sementara metadata tetap terhapus. Kegagalan per objek juga dapat menghasilkan status pekerjaan sukses. [Pembersihan bukti](../../../app/services/attendance_evidence_service.py) kini memeriksa tujuan, membatasi jalur lokal, mengunci kunci objek, menjaga objek bersama dan mencatat kegagalan berdasarkan ID. Metadata yang gagal tetap dapat dicoba ulang. Pratinjau dapat sudah terhapus saat penghapusan asli gagal. [Pelaksana](../../../app/jobs/run_cleanup.py) meneruskan status gagal. Periksa jumlah held untuk seluruh bukti jatuh tempo yang terlindungi, scanned untuk batch yang diproses, deleted untuk metadata terhapus, shared untuk objek bersama yang dipertahankan dan failed untuk kegagalan.

[Penahanan](../../../app/services/privacy_holds.py) berlaku sejak pengajuan sampai ditolak atau dilepas. Pekerjaan memakai kunci transaksi bersama agar perubahan penahanan tidak terjadi di tengah batch. Penahanan baru menunggu batch yang sudah berjalan. Hentikan pekerjaan sebelum menerima perintah darurat. Batas akses normal tetap berlaku. Filter berlaku pada selfie, foto patroli, foto aktivitas Cleaning berdasarkan akun pelaku saat pendaftaran, foto perjalanan dan koreksi Driver, koordinat kehadiran dan templat biometrik. [Audit](../../../app/jobs/prune_audit_history.py) menjaga antrean foto terbuka serta keputusan perkara yang masih aktif.

## Pengulangan aman

PostGIS sementara dengan data sintetis dan direktori berkas sementara. [Uji register](../../../tests/test_privacy_cases.py) memeriksa penahanan sebelum dan setelah konfirmasi, pelepasan, kegagalan penyimpanan, pengulangan, objek bersama, tujuan tidak sesuai dan pemulihan. Simulasi mengembalikan berkas, pratinjau dan metadata kedaluwarsa ke basis data uji dengan register terkini. Pembersihan menghapusnya kembali, putaran berikutnya kosong. [Uji akses](../../../tests/test_retention_policy.py) memeriksa penolakan setelah kedaluwarsa sebelum pembacaan objek.

```sh
scripts/test-isolated.sh tests/test_privacy_cases.py tests/test_retention_jobs.py tests/test_cleaning_area_assignments_api.py::test_checklist_and_issue_photos_are_stored_with_metadata tests/test_photo_proofs.py::test_local_deletion_request_is_owned_and_hr_only tests/test_retention_policy.py tests/test_driver_retention.py
```

## Sebelum aktivasi

Tahan penjadwalan sampai [10](../issues/10-privacy.md) disahkan. Simulasi belum mencakup pemulihan dump lengkap, versi objek S3, semua lampiran, pergantian akun Cleaning, arsip lokal perangkat atau cadangan. Isolasi hasil pemulihan, cocokkan penahanan dan pencabutan terbaru dengan berkas resmi di luar snapshot, ulangi penghapusan dan verifikasi lintas organisasi bersama pemeriksa kedua sebelum membuka akses. Jeda pekerjaan jika tidak dapat melakukan rekonsiliasi. Pemulihan data dari cadangan memerlukan keputusan terpisah.

Hasil akhir lokal — 12 uji backend lulus. Setelah perapian deklarasi dependensi, ketiga uji privasi juga lulus ulang. Ada dua peringatan deprekasi pada dependensi pengujian.
