# Tangani kegagalan GPS, wajah, jadwal dan pulang

Status: needs-triage

P0 · Fase 3 · Penanggung jawab usulan — Android + API

Prasyarat langsung — [02](02-perangkat.md), [29](29-privasi.md)

## Tujuan dan kondisi awal

Ikuti butir 8–11, 13 dalam [spesifikasi](../spec.md). Uji alur sesuai kewenangan pengguna dan lokasi.

Kebijakan lokasi dan antarmuka absensi sudah terpisah. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [app/attendance/services/geofence.py](../../../app/attendance/services/geofence.py), [mobile/lib/features/attendance/presentation/attendance_flow_screen.dart](../../../mobile/lib/features/attendance/presentation/attendance_flow_screen.dart)

## Ruang lingkup dan kontrak

Tampilkan akurasi dan panduan 30 detik, jeda wajah, pengajuan tanpa jadwal, pengingat pulang dan koreksi sesuai Q8–11. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q8 — Perbarui posisi selama 30 detik. Tampilkan akurasi, jarak, panduan, dan bantuan supervisor. Terapkan kebijakan efektif di server.
- Q9 — Pandu pencahayaan dan posisi wajah. Setelah tiga kegagalan, jeda 60 detik. Jika berulang, tawarkan bantuan supervisor dan pengajuan pembaruan wajah melalui HR. Kegagalan saja tidak mengunci akun permanen.
- Q10 — Jika kebijakan mengizinkan, sediakan Ajukan Kehadiran Tanpa Jadwal dengan verifikasi wajah, GPS, lokasi berwenang, alasan dan persetujuan sebelum disahkan.
- Q11 — Ingatkan 15 menit sebelum akhir shift serta 15 dan 60 menit sesudahnya jika belum pulang. Ikuti batas kebijakan untuk Belum check-out. Koreksi memerlukan alasan dan bukti. Jangan membuat jam pulang otomatis.
- Q13 — Siapkan izin luring sebelum shift ketika daring jika diizinkan dan tampilkan kesiapan di beranda. Tanpa izin sah, gunakan kehadiran darurat dengan verifikasi supervisor dan persetujuan independen sesuai ADR 0010.
- Q77 — Supervisor mencatat gangguan dan bukti, pihak independen menyetujui kehadiran darurat, HR merekonsiliasi sebelum dampak penggajian. Cegah duplikasi dan audit pengecualian.

## Uji dan kriteria penerimaan

- [x] Uji batas radius, percobaan ketiga dan jeda 60 detik, shift malam, pengingat −15/+15/+60 menit. Tanpa izin luring arahkan ke supervisor.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Cegah pengesahan otomatis atau persetujuan sendiri. Pertahankan kebijakan server saat UI dipulihkan.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Verifikasi lokal dan daftar uji perangkat](../verification-05.md). Status pelaksanaan di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi — tambah proyeksi opsional session.policy (unscheduled, target_latitude, target_longitude, max_accuracy_meters) untuk lokasi berwenang dan checkout_deadline pada record aktif. Klien lama mengabaikan tambahan. Gunakan time_exception_reason dan alur review yang ada. Pada kebijakan berversi tanpa jadwal, tolak bila wajah atau geofence tidak diwajibkan atau posisi tidak di dalam radius. POST /attendance/records/{id}/checkout-corrections menerima actual_check_out berzona, reason dan evidence (referensi bukti), hanya milik sendiri setelah batas, 422 untuk masukan salah dan 409 untuk konflik. Simpan pending pada tabel koreksi yang ada, tanpa mengubah jam pulang. Pengingat lokal saat beranda aktif.

Tambahan sebelum membuka tinjauan — GET /attendance/records/{id}/checkout-corrections untuk peninjau independen dalam cakupan, POST /attendance/checkout-corrections/{id}/review menggunakan AttendanceReviewRequest. Validasi ulang periode, istirahat, serah terima dan perhitungan durasi saat persetujuan. Kamera mengirim frames sesuai tantangan yang sudah diterbitkan.

Aturan versi JSON baru allow_unscheduled_attendance bernilai false bila absen. Portal menandai aktivasi sebagai risiko. Kode konflik attendance_unscheduled_disabled (409) diarahkan ke supervisor. Aturan lama tanpa versi dan kebijakan pengemudi tetap pada jalurnya.

Lanjutan Q11 — alarm lokal Android berdasarkan scheduled_check_out dari catatan sendiri. Tanpa API atau skema baru. Minta izin notifikasi lewat aksi pengguna, akses alarm presisi opsional. Hapus alarm pada pergantian pemilik, keluar atau pulang. Pulihkan sesudah boot dan pembaruan aplikasi. Jangan simpan token atau bukti di alarm.

- [x] T11a · Notifikasi ketika proses aplikasi ditutup dan pembatalan setelah pulang. [Hasil uji API 36](../verification-05.md) dan [skrip](../checkout-probe.sh).
