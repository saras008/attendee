# Tiket 24 · Lonjakan sinkronisasi absensi

31 Desember 2026 · basis 0bab090 dengan perubahan lokal · pemeriksa Codex · [Tiket](issues/24-beban.md)

## Cara mengulang

Dari akar proyek dengan lingkungan Python proyek dan Docker lokal yang memiliki citra PostGIS 16-3.5, jalankan `scripts/test-isolated.sh --pilot-capacity`. Jalankan `.venv/bin/ruff check tests/test_pilot_capacity.py` untuk lint. Peluncur membuat PostGIS sementara di tmpfs, memeriksa penanda database sebelum fixture dan membersihkan kontainer saat keluar. Alat tidak menerima URL target dan tidak memanggil server staging atau produksi.

[Uji](../../tests/test_pilot_capacity.py) menyiapkan 50 pegawai dengan akun berbeda di satu organisasi sintetis. Setelah persetujuan dan pendaftaran wajah uji, setiap perangkat sintetis login dengan bukti bertanda tangan, membuat sesi dan menandatangani satu kiriman luring dengan GPS dan bingkai gambar sintetis. Kiriman ditahan sampai semua siap. Jam pengukuran dimulai ketika seluruh antrean dilepas. Maksimal delapan pengirim aktif, masing-masing mengulang kiriman yang sama dengan ID batch baru. Retry tidak menambah penyebut. Status pending_review berarti server menerima untuk tinjauan. Persetujuan manusia berada di luar waktu pengukuran.

Waktu antrean dihitung sejak pelepasan hingga tugas pengirim dimulai. Latensi API mencakup permintaan pertama sampai respons. Waktu sinkronisasi mencakup keduanya. P95 menggunakan observasi ke-48 dari 50. Puncak pekerjaan inferensi menghitung pekerjaan yang sedang berjalan dan menunggu, tanpa membedakan keduanya. Waktu inferensi termasuk antrean. Pencocokan memeriksa ID lokal, ID penerimaan, pegawai, organisasi, catatan, verifikasi, GPS, jumlah foto dan SHA-256 dari isi setiap bukti.

## Batas

Skenario ini memadatkan target 50 transaksi dalam 10 menit menjadi satu lonjakan pemulihan. Akun, login dan pembuatan sesi merupakan persiapan. FastAPI dijalankan dalam proses dengan penyimpanan lokal, tanpa penundaan jaringan eksternal. Model deteksi, kualitas dan embedding deterministik menggantikan ONNX. Fixture menonaktifkan pembatasan laju dan memakai waktu berlaku sesi panjang. Tidak mengukur Redis, kapasitas ONNX, ukuran swafoto nyata, latensi perangkat, jaringan pilot, atau persaingan dengan laporan dan notifikasi. Tidak menyimpulkan kapasitas produksi atau mengubah konkurensi produksi. Lanjutkan dengan lingkungan khusus, dua tenant, model yang telah disetujui, penyimpanan setara produksi, pengamatan CPU, memori dan saturasi worker sebelum perluasan. Hentikan pengujian bila terjadi kehilangan bukti, akses lintas tenant atau duplikasi.

## Hasil lokal

Uji lulus dalam 69,31 detik termasuk persiapan, dengan dua peringatan pytest. Ruff dan sintaks Bash bersih.

| Ukuran | Hasil |
|---|---|
| Diterima secara teknis | 50/50 (100%) untuk tinjauan, 0 penolakan |
| Pengiriman ulang | 50/50 mengembalikan ID semula, 0 transaksi ganda |
| Integritas | 50 catatan, 50 peristiwa, 50 foto cocok, 0 hilang |
| P95 antrean pengirim | 23,306 detik |
| P95 permintaan sinkronisasi pertama | 3,618 detik |
| P95 sejak pemulihan | 26,1218 detik, target ≤60 detik |
| Terakhir diterima sejak pemulihan | 29,3204 detik, target ≤600 detik |
| Inferensi sintetis | 100 pekerjaan, puncak 3 untuk batas 4, P95 7,8 ms |

Kontribusi antrean pengirim dominan pada konfigurasi ini. Jangan menjumlahkan P95 kedua komponen. Hasil belum mengukur batas saturasi infrastruktur. Verifikasi operasional tiket 31 dan 32 serta uji lingkungan setara pilot masih terbuka.

## Gelombang ketujuh · 1 Januari 2027 WIB

Dua pengukuran standar dengan `bash scripts/test-isolated.sh --pilot-capacity` pada host bersama menghasilkan P95 74,33 detik (gagal) dan 15,01 detik (lulus). Masing-masing menerima 50 transaksi unik dan memeriksa 50 pengiriman ulang. [Kedua hasil mentah](verification-24-wave7.json) disimpan. Simulasi infrastruktur lain terdeteksi pada host. Belum ada bukti kestabilan pada host khusus atau dengan inferensi nyata.

Gelombang 11 · [Bukti HTTP dua proses dan Redis](capacity-wave11.md). Hasil lokal belum mengesahkan kapasitas produksi.
