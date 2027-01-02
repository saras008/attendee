# Gelombang 17 · Kualifikasi standar 1.000 akun

**Kualifikasi gagal karena P95 melewati batas sebesar 12,3848 detik.** Jangan menaikkan beban. Ulangi profil standar pada host khusus setelah meninjau penyebab kegagalan. [Tiket 38](issues/38-skala.md) masih parsial. Pengujian ini tidak memberikan persetujuan produksi.

## Hasil

[Data agregat](perf-wave17.json) dari pengujian lokal tanggal 2 Januari 2027 WIB. Kode keluar peluncur 1. Pytest mencatat satu kegagalan pada ambang waktu dan sepuluh peringatan deprekasi dalam 219,71 detik. [Pemeriksa tingkat](../../scripts/scale_mobile.py) memerlukan seluruh transaksi dan pengulangan, tanpa penundaan awal melewati batas. [Tes](../../tests/test_pilot_capacity.py) memeriksa nilai P95 asli sebelum pembulatan.

| Ukuran | Terukur | Syarat |
|---|---:|---:|
| Akun terdaftar | 1.000 | 1.000 |
| Transaksi diterima untuk ditinjau | 300 | 300 |
| Pengulangan dengan ID yang sama | 300 | 300 |
| Tidak sempat dikirim | 0 | 0 |
| P95 sejak pemulihan sampai penerimaan pertama | 72,3848 dtk | ≤60 dtk |
| Pengosongan termasuk pengulangan | 75,324 dtk | ≤600 dtk |

Persiapan 140,244 detik berada di luar pengukuran lonjakan. P95 waktu tunggu pengirim 71,2394 detik. P95 permintaan pertama 2,1426 detik. Persentil kedua komponen dihitung terpisah dan tidak dijumlahkan. Saat lonjakan tercatat 18.600 perintah SQL dan puncak 8 koneksi bersamaan. Beban rata-rata host satu menit di awal 12,02 dan akhir 11,04.

P95 antrean sendiri sudah melewati 60 detik. Investigasi waktu tunggu di delapan pengirim dan biaya pembukaan 600 koneksi dalam 600 peminjaman pada profil standar. Pengamatan ini belum membuktikan bahwa PostgreSQL jenuh. Pertahankan profil standar sebagai tolok ukur dan ukur perubahan penjadwalan atau pool secara terpisah.

## Metode dan batas

[Kontrol HTTP 50 akun](perf-wave16.md) sebelumnya lulus. Pengukuran saat ini menggunakan FastAPI TestClient, satu proses dan PostGIS sementara. Delapan pengirim mengulang setiap transaksi sebelum mengambil transaksi berikutnya. Tidak memakai opsi pool klaster atau prioritas kiriman awal. Pengujian memeriksa kecocokan peristiwa, catatan, lokasi GPS, pemilik dan hash foto. Status pending_review berarti menunggu tinjauan. Bukti biometrik sintetis dan penyimpanan lokal belum mengukur kinerja vendor, perangkat, proxy atau jaringan publik.

Host dipakai bersama. Regresi berat ditunda selama kualifikasi. Pengukuran ini memakai salinan direktori kerja pada awal pengujian, tanpa memastikan seluruh perbaikan lint paralel ikut terukur. Perbandingan dengan profil HTTP tidak mengisolasi efek perubahan kode. Beban 5.000 dan 10.000 akun tidak dijalankan.

## Pengulangan

Dari akar proyek jalankan peluncur terisolasi berikut pada host uji khusus.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --scale-capacity 1000
```
