# Sediakan pelaporan masalah oleh petugas

Status: needs-triage

P1 · Fase 5 · Penanggung jawab usulan — Android

Prasyarat langsung — [23](23-tiket.md)

## Tujuan dan kondisi awal

Ikuti butir 32 dalam [spesifikasi](../spec.md).

Profil merupakan titik masuk bantuan. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/features/profile/presentation/profile_screen.dart](../../../mobile/lib/features/profile/presentation/profile_screen.dart)

## Ruang lingkup dan kontrak

Hubungkan formulir kategori dan keterangan ke kontrak 23, pratinjau diagnostik opsional dan riwayat milik sendiri. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q32 — Sediakan Laporkan Masalah dengan nomor tiket, kategori, keterangan, waktu, versi, status dan tanggapan. Petugas dapat meninjau diagnostik opsional sebelum mengirim. Jangan sertakan data sensitif otomatis.

## Uji dan kriteria penerimaan

- [x] Kirim dua kali saat koneksi lambat. Satu nomor tiket, detail dapat dilihat pemilik, batal diagnostik tidak mengirim payload tambahan.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan lampirkan bukti otomatis. Sediakan kontak bantuan saat layanan gagal.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil pengujian otomatis dan build staging](../verification-13.md). Penutupan formal menunggu tiket 23.

## Comments

Sebelum implementasi · Tetap gunakan API pelapor tiket 23, tanpa queue atau perubahan skema. Versi paket Android pada app_version bila tersedia. Hanya setelah persetujuan eksplisit, sisipkan teks diagnostik yang ditinjau (tingkat API Android dan mode build) dalam batas 2.000 karakter message. Pengulangan payload sama memakai request_id sama selama formulir aktif. Balasan dan buka kembali menyertakan revision. Konflik 409 memerlukan pembaruan riwayat. Tidak ada pengiriman latar belakang.
