# Uji izin administrasi dan pemulihan perangkat

Status: needs-triage

P0 · Fase 2 · Penanggung jawab usulan — Keamanan + Web

Prasyarat langsung — [02](02-perangkat.md)

## Tujuan dan kondisi awal

Ikuti butir 53–55 dalam [spesifikasi](../spec.md).

Direktori, keputusan, suspend dan revoke tersedia. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [app/api/v1/endpoints/device_management.py](../../../app/api/v1/endpoints/device_management.py), [tests/test_device_replacements.py](../../../tests/test_device_replacements.py)

## Ruang lingkup dan kontrak

Uji matriks peran, batas lokasi, autentikasi tambahan serta riwayat dan metadata Q53. Lengkapi kekurangan minimum untuk pilot. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q53 — Tampilkan petugas, lokasi, model HP, Android, versi aplikasi, status perangkat, kontak dan sinkronisasi terakhir, risiko dan tanggal registrasi. Jangan kumpulkan IMEI, nomor seri atau MAC.
- Q54 — Tangguhkan perangkat hilang, verifikasi identitas, tinjau permintaan melalui HR, setujui dan aktifkan pengganti lalu kirim pemberitahuan keamanan. Tampilkan alasan, status, riwayat, bukti dan tindakan sesuai izin. Ikuti ADR 0009–0010 termasuk batas pemindahan mandiri sekali dalam 30 hari.
- Q55 — Super Admin mengelola platform dan versi minimum. Super Admin serta admin organisasi mengelola fitur, branding, pemantauan dan laporan dalam lingkupnya. HR mengelola kebijakan absensi dan pemulihan. Admin organisasi dan supervisor dapat melihat kebijakan sesuai lingkup. Supervisor dapat mengajukan pemulihan. Pemulihan oleh admin lain serta penanganan laporan oleh HR dan supervisor memerlukan izin khusus. Batasi monitoring HR dan supervisor. Server memeriksa lingkup, autentikasi tambahan dan audit tindakan sensitif.

## Uji dan kriteria penerimaan

- [x] Coba akses silang dengan fixture dua organisasi, persetujuan tanpa autentikasi tambahan dan pengajuan berulang. Buktikan penolakan tanpa perubahan.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan perluas izin bawaan. Tarik hak tambahan jika cakupan gagal, pertahankan audit.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Matriks dan hasil verifikasi otomatis](../verification-20.md). Penutupan formal menunggu prasyarat 02.

## Comments

Kontrak sebelum perubahan · GET /admin/devices mempertahankan respons lama, menambah tampilan decisions dan referrals untuk HR/Super Admin, lokasi utama, risiko APK akun (30 hari), sinkronisasi absensi luring terakhir berdasarkan pemakaian izin, alasan dan status bukti identitas. Supervisor hanya melihat bawahan langsung di organisasi dan lingkup lokasi sendiri. POST /admin/device-referrals/{binding_id} menerima reason (3–500 karakter). Laporan dicatat di audit tanpa memberikan akses, memutus sesi atau menggantikan verifikasi identitas. 403 untuk peran tidak berwenang, 404 untuk objek di luar lingkup, 409 untuk laporan ganda. Tidak ada skema atau izin bawaan baru. Lindungi target Super Admin. Tangguh segera mengikuti ADR 0009, cabut dan keputusan tetap memerlukan MFA baru.

Pemeriksaan keputusan — tolak persetujuan pemulihan bila bukti verifikasi wajah dan keaktifan yang terikat petugas tidak valid (409), atau peninjau adalah pelapor pada ikatan yang sama (403). Perbarui metadata aplikasi yang tersedia saat kontak bertanda tangan. Akses ekspor diuji di endpoint laporan yang ada.
