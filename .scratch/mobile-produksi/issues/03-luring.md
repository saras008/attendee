# Uji pekerjaan saat koneksi terputus

Status: needs-triage

P0 · Fase 3 · Penanggung jawab usulan — Android + API

Prasyarat langsung — [30](30-penerimaan.md), [08](08-keamanan.md)

## Tujuan dan kondisi awal

Verifikasi pemulihan antrean kehadiran, patroli, checklist dan foto setelah aplikasi ditutup. Periksa duplikasi serta status SOS saat pengiriman gagal.

Lihat [spesifikasi pilot](../spec.md).

Worker berkala mengembalikan hasil driver setelah memproses antrean lain. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/core/sync/background_sync.dart](../../../mobile/lib/core/sync/background_sync.dart), [app/attendance/services/offline_grants.py](../../../app/attendance/services/offline_grants.py), [mobile/test/core/sync](../../../mobile/test/core/sync)

## Ruang lingkup dan kontrak

Pisahkan hasil per antrean dan pemilik. Pulihkan draf, jadwalkan ulang kegagalan sementara, jalankan saat aktif dan koneksi pulih. Pisahkan pengiriman dan tinjauan. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q4 — Dukung kehadiran sesuai izin luring, patroli, checklist, dan bukti pekerjaan dengan sinkronisasi otomatis. Tampilkan dengan jelas ketika SOS belum terkirim.
- Q12 — Enkripsi antrean persisten. Cegah duplikasi saat kirim ulang. Pisahkan status pengiriman dan pemeriksaan sesuai ADR 0025. Tampilkan Menunggu Sinkronisasi, Mengirim data, Menunggu pemeriksaan, Kehadiran tercatat, atau Perlu tindakan sesuai tahap. Saat batas pengiriman habis, arahkan ke supervisor untuk validasi manual.
- Q13 — Siapkan izin luring sebelum shift ketika daring jika diizinkan dan tampilkan kesiapan di beranda. Tanpa izin sah, gunakan kehadiran darurat dengan verifikasi supervisor dan persetujuan independen sesuai ADR 0010.
- Q14 — Pulihkan bukti absensi, foto kebersihan, draf checklist, patroli, bukti driver dan pengajuan tertunda setelah aplikasi ditutup atau HP mati. Pisahkan per pengguna dan organisasi. Lanjutkan saat sistem mengizinkan atau aplikasi dibuka.
- Q25 — Saat aktif, coba kirim segera ketika jaringan pulih. Periksa seluruh antrean saat dibuka dan gunakan penjadwalan Android di latar belakang. Prioritaskan SOS, absensi, bukti mendekati kedaluwarsa, patroli dan perjalanan, lalu kebersihan dan lainnya. Laporkan hasil per antrean dan pisahkan kegagalan.
- Q26 — Saat server terganggu, tampilkan pemberitahuan dan waktu pembaruan jadwal tersimpan. Ikuti izin luring untuk absensi, kewenangan tersimpan untuk checklist, kebijakan patroli, autentikasi lokal Bukti Saya dan jalur SOS Q17. Persetujuan, pergantian perangkat dan perubahan sensitif menunggu koneksi.
- Q47 — Satukan status antrean dengan jumlah, ukuran, progres, alasan gagal, waktu percobaan terakhir, coba lagi dan sinkronisasi manual. Pisahkan pemeriksaan dari pengiriman dan cegah penghapusan tidak sengaja.

## Uji dan kriteria penerimaan

- [ ] Putus setelah simpan dan sesudah penerimaan server. Matikan HP, ulangi ID, gagalkan satu antrean. Satu efek per ID, izin kedaluwarsa masuk jalur manual, P95 aktif ≤60 detik.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jaga pembaca format lama dan kunci. Jangan hapus bukti tertunda saat logout atau rollback.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Verifikasi otomatis dan langkah uji perangkat](../verification-03.md). Penerimaan fisik dan pengukuran P95 masih terbuka.

## Comments

Putaran 3 menambahkan prioritas, pemicu sinkronisasi dan mode terbatas sesuai Q25–Q26. Uji kegagalan satu antrean saat antrean lain berhasil.

Q47 menetapkan satu pusat status seluruh antrean dengan tindakan pemulihan.

Kontrak sebelum implementasi — pertahankan endpoint, status HTTP, verifikasi server dan enkripsi v1. Kirim ulang batch absensi dengan ID stabil dan isi yang sama. Metadata percobaan lokal bersifat opsional. Pisahkan kegagalan permanen, gangguan sementara dan sesi yang berakhir. Tiket 30 belum terverifikasi sehingga hasil sinkronisasi ini tidak membuktikan pemulihan server dari backup.

Pengetatan sebelum perubahan API — POST /attendance/sync/batches dengan ID batch baru yang sudah dipakai tetapi muatan atau ikatan berbeda akan mendapat 409. Pengulangan identik menerima hasil asli. Simpan ringkasan SHA-256 internal pada JSON item_results yang ada, tanpa menambah kolom, mengekspos ringkasan atau mengubah respons sukses. Untuk catatan lama tanpa ringkasan cocokkan daftar ID jika tersedia dan pertahankan pembaca lama.

[Gelombang 16 · Pemulihan antrean](../fault-wave16.md).

[Gelombang 18](../sync-wave18.md) · Pembacaan batch dan kejadian pertama disatukan setelah penguncian karyawan.
