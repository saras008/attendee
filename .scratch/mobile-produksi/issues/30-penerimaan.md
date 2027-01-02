# Lindungi transaksi terkonfirmasi saat pemulihan

Status: needs-triage

P0 · Fase 3 · Penanggung jawab usulan — Backend + Penyimpanan

Prasyarat langsung — [02](02-perangkat.md), [29](29-privasi.md)

## Tujuan dan kondisi awal

ID bukti dan arsip lokal tidak membuktikan ketahanan pemulihan server. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [app/attendance/services/sync_service.py](../../../app/attendance/services/sync_service.py), [app/backups/reconcile.py](../../../app/backups/reconcile.py), [docs/adr/0039-penerimaan-bukti-mobile.md](../../../docs/adr/0039-penerimaan-bukti-mobile.md)

## Ruang lingkup dan kontrak

Petakan ID bukti dan transaksi per organisasi. Simpan referensi yang dapat direkonsiliasi secara independen sebelum konfirmasi. Bedakan diterima dari disetujui. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q12 — Enkripsi antrean persisten. Cegah duplikasi saat kirim ulang. Pisahkan status pengiriman dan pemeriksaan sesuai ADR 0025. Tampilkan Menunggu Sinkronisasi, Mengirim data, Menunggu pemeriksaan, Kehadiran tercatat, atau Perlu tindakan sesuai tahap. Saat batas pengiriman habis, arahkan ke supervisor untuk validasi manual.
- Q74 — Lindungi transaksi yang sudah dikonfirmasi sesuai [ADR 0039](../../../docs/adr/0039-penerimaan-bukti-mobile.md). Uji rekonsiliasi independen dan perketat pemulihan bila perlu.

## Uji dan kriteria penerimaan

- [x] Simulasikan respons hilang, penyimpanan gagal dan pemulihan ke waktu lebih awal. Ulangi ID dengan isi sama lalu berbeda. Hasil tunggal atau konflik tercatat.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Migrasi aditif. Jangan menghapus catatan pemulihan saat rollback. Hentikan konfirmasi jika ketahanan tidak dapat dibuktikan.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Verifikasi lokal](../verification-30.md) dan [panduan operator](../../../docs/mobile-receipts.md). Latihan bencana penuh serta verifikasi prasyarat masih terbuka.

## Comments

Kontrak sebelum implementasi — respons sukses tetap. Gate produksi memakai replika fisik PostgreSQL bernama dan verifikasi penyimpanan bukti di luar database. Bila belum terverifikasi, kembalikan 503 sementara dan kirim ulang ID yang sama. Perubahan isi untuk ID yang sudah dipakai menghasilkan 409 atau penolakan item altered_event. Pertahankan otorisasi server dan pembaca catatan lama. Bandingkan transaksi sebelum cutover, hentikan bila ada selisih. Tidak ada perubahan kolom atau migrasi.

Kontrak tambahan sebelum modifikasi presign — UUID versi 5 dicadangkan untuk objek final buatan server. POST /sync/presign menolak permintaan URL tulis dengan versi ini (422). Aplikasi menggunakan UUID acak versi 4. URL sementara lama harus kedaluwarsa sebelum aktivasi.

Pemulihan driver sebelum perubahan — POST /driver/offline/{key}/recover yang diulang oleh pemeriksa berwenang yang sama dengan waktu akhir dan alasan sama akan mengembalikan hasil 200 sebelumnya. Perubahan isi tetap 409. Terapkan konfirmasi replika dan konflik isi ke SOS driver daring.

Gelombang 10 · [Pengujian gangguan dan pemulihan](../resilience-wave10.md). Penulisan lokal atomik, kegagalan inisialisasi S3 mengembalikan 503. Pertahankan ID saat mencoba ulang. Sediakan bucket terlebih dahulu untuk staging dan produksi.

[Gelombang 16 · Validasi tanda terima](../fault-wave16.md).

[Gelombang 18](../sync-wave18.md) · Pengiriman ulang dan perubahan bukti diuji di PostGIS sementara.
