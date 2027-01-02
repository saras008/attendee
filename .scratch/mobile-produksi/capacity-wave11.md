# Sinkronisasi HTTP lokal untuk 24 dan 38

Jalankan dari akar repo dengan Docker aktif, satu per satu.

```sh
bash scripts/test-isolated.sh --mobile-sync-http 50
bash scripts/test-isolated.sh --mobile-sync-http 1000
```

[Uji](../../tests/test_mobile_sync_http.py) memakai PostGIS sekali pakai, dua proses Uvicorn dengan pool masing-masing delapan koneksi tanpa overflow, Redis bersama dan penyimpanan sementara bersama. Login disiapkan lewat TestClient. Sinkronisasi melewati TCP lokal. Pengiriman ulang memakai batch baru pada proses lain. Pemeriksaan mencakup identitas penerimaan, pemilik, GPS, hash foto dan penghitung Redis dua kali per pengguna dalam jendela uji 900 detik.

| Akun | Aktif | Unik | Kirim ulang | P95 sinkronisasi | P95 API | Sampai selesai termasuk pengulangan |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 50 | 50 | 50 | 14570.4 | 9610.8 | 14.978 |
| 1000 | 300 | 300 | 300 | 22343.8 | 1236.5 | 22.935 |

P95 dalam milidetik, durasi total dalam detik. [Metrik kedua proses](capacity-wave11.json). Seluruh transaksi berhasil tanpa duplikasi. Host dipakai bersama sehingga dua tingkat ini tidak dapat dibandingkan sebagai kurva kapasitas. Inferensi sintetis, tanpa TLS atau penyeimbang beban. Ulangi pada host khusus dengan inferensi aktual dan jaringan terukur.

Hasil dengan pool tidak membatalkan [pelanggaran 60 detik pada konfigurasi standar](verification-38.md). Selidiki perbedaan konfigurasi, anggaran koneksi dan antrean sebelum memperluas uji HTTP ke 5.000 atau 10.000 akun. Tiket 38 tetap tertahan.
