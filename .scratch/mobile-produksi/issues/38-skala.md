# Ukur kapasitas perluasan dan isolasi worker

Status: needs-triage

P1 · Fase 7 · Penanggung jawab usulan — SRE + Backend

Prasyarat langsung — [24](24-beban.md), [27](27-rilis.md)

## Tujuan dan kondisi awal

Target pertumbuhan melampaui ukuran pilot. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [scripts/load_test.py](../../../scripts/load_test.py)

## Ruang lingkup dan kontrak

Uji 1.000/300 lalu 5.000/1.500 dan 10.000/3.000 per 10 menit bertahap. Pisahkan pekerjaan berat menurut bottleneck terukur. Tidak termasuk perluasan produksi tanpa keputusan 35.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q61 — Uji dengan data sintetis untuk 50/50, 1.000/300, 5.000/1.500 dan 10.000/3.000 pengguna terdaftar/transaksi absensi dalam 10 menit. Sertakan foto, wajah, GPS dan sinkronisasi serentak setelah gangguan. Ini sasaran uji.
- Q62 — Pertahankan FastAPI, PostgreSQL/PostGIS dan Redis. API menangani login, otorisasi, lokasi dan jadwal. Ukur kapasitas proses wajah khusus. Pisahkan bertahap pekerjaan notifikasi, laporan besar, foto nonkritis, rekap dan pembersihan terjadwal berdasarkan beban. Tunggu semua validasi wajib sebelum keputusan kehadiran.

## Uji dan kriteria penerimaan

- [ ] Laporkan batas lulus per tingkat, rasio sukses, P95, waktu pengosongan antrean dan penggunaan sumber daya. Syarat perluasan mengikuti beban tahap tujuan.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan perluas di atas kapasitas teruji. Hentikan pengujian saat saturasi dan kembalikan konfigurasi worker.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum perubahan · Gunakan ulang simulasi 24 dalam PostGIS baru, tiga tingkat berurutan setelah baseline 50/50. Hitung akun terdaftar terpisah dari pengirim aktif. Pisahkan thread inferensi melalui opsi mati secara bawaan, tunggu hasilnya. Ukur antrean, durasi, CPU proses, RSS dan integritas. Hentikan kenaikan tingkat saat ada kegagalan, P95 di atas 60 detik atau waktu pengosongan melampaui 600 detik. Tidak ada perubahan endpoint atau konfigurasi produksi.

[Pengujian kapasitas dan batas pengukuran](../verification-38.md).

Gelombang 6 · Uji pembanding terpisah. Ubah hanya penjadwalan pengirim simulasi dengan opsi --first-pass. Pertahankan delapan slot, kirim seluruh transaksi awal sebelum pengulangan identik, cocokkan semua respons dan hash, hitung pengosongan termasuk retry. Pertahankan pengujian lama sebagai kontrol dan syarat sebelum perluasan. Tidak ada perubahan aturan absensi atau akses produksi.

Gelombang 7 · Gunakan hasil batch terikat organisasi dan pekerja dalam transaksi yang sama. Bentuk respons sebelum objek ORM kedaluwarsa, kirim setelah commit sukses dan pemeriksaan durabilitas. Pertahankan rekonstruksi batch lama, pemeriksaan pengiriman ulang dan aturan penerimaan. Ulangi pengukuran standar 1.000/300.
