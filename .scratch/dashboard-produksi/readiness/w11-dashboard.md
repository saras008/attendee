# Gelombang 11 · Agregasi dashboard

Untuk ringkasan lengkap, empat pembacaan terkait cakupan dan hitungan langsung kini memakai dua perintah PostgreSQL.

- Kueri cakupan memakai UNION ALL untuk mengambil lokasi dan pilihan organisasi dalam satu snapshot. Akun dengan akses seluruh organisasi tetap dapat melihat organisasi tanpa lokasi. Akun terbatas hanya menerima pilihan organisasi dari lokasi yang diizinkan. Struktur SQL bisa digunakan kembali, sedangkan parameter hak akses dikirim ulang setiap permintaan.
- Jumlah karyawan dan kehadiran per lokasi dihitung terpisah lalu dikembalikan lewat satu UNION ALL. Pengelompokan berdasarkan karyawan dan tugas dipertahankan. Filter layanan karyawan saat ini tetap terpisah dari filter layanan ketika kehadiran dicatat.
- Subkueri karyawan memakai hasil pembatasan peran secara langsung. Seluruh filter organisasi, kantor, dan layanan diterapkan di server. Tidak ada perubahan skema atau hasil agregasi yang disimpan lintas sesi di bagian ini.

Pada campuran 200 permintaan dashboard penuh per 1.000 permintaan, penghematan struktural kedua penggabungan adalah 400 perintah SQL bila keduanya dijalankan. Penghematan aktual dan p95 dipengaruhi cache, volume data, antrean dan kapasitas host.

Pengujian PostGIS sementara memakai perintah berikut.

```sh
bash scripts/test-isolated.sh tests/test_dashboard_aggregation.py \
  tests/test_dashboard_isolation.py::test_mixed_scope_and_live_revocation \
  tests/test_dashboard_summary_round2.py::test_pending_review_and_rejected_activity_alerts \
  tests/test_dashboard_summary_round7.py::test_rejected_activity_retains_scope_and_original_service
```

Ruff untuk nama dan impor serta kompilasi PostgreSQL asyncpg lulus untuk empat bentuk cakupan dan empat variasi peran. Hasil regresi PostGIS dan pengukuran HTTP dilaporkan bersama pengujian kandidat Gelombang 11.
