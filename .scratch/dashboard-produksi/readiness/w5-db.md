# Gelombang 5 · PostgreSQL dua host

Primary memakai volume PostgreSQL sendiri. Secondary menyalin data ke
subdirektori `replica` di volume lokal terpisah dan tetap dalam recovery.
Kedua API menulis ke primary. HBA membatasi akses jarak jauh dari IP privat
secondary ke login API dan replikasi melalui TLS dan SCRAM.

- Isi `DB_TLS_CERT_B64` dan `DB_TLS_KEY_B64` dari PEM berbeda pada setiap host
  dengan SAN IP privat masing-masing. Sertakan SAN DNS untuk nama layanan
  lokal yang diverifikasi klien. Isi `DB_TLS_CA_B64` dengan CA tepercaya.
  Enkode satu baris. Base64 bisa dibaca kembali oleh pengguna yang dapat
  mengakses Docker atau berkas env. Batasi akses dan hindari log konfigurasi.
- Samakan kedua IP, `RECEIPT_STANDBY` dan `ATTENDANCE_REPLICA_PASSWORD`.
  Job grant menyediakan slot fisik setelah transaksi hak akses berhasil.
  Secondary memeriksa slot melalui TLS verify-full sebelum menyalin data.
  Jika bootstrap terputus dan meninggalkan `replica.creating`, periksa
  penyebab dan simpan bukti sebelum DBA memulai ulang penyalinan.
- Verifikasi SNAT dan ACL antarmesin, kesesuaian SAN, laju WAL terhadap
  batas slot 4 GB, pemulihan cadangan terpisah dan prosedur promosi dengan
  isolasi primary lama. Tidak ada promosi otomatis. Kegagalan primary
  menghentikan penulisan kedua API.

## Verifikasi lokal

Build image linux/amd64 berhasil. `python3 scripts/drill_receipt_tls.py --cluster`
lulus dengan dua PostGIS sementara di jaringan internal, secondary dimulai
lebih dulu, TLS streaming, pembacaan standby, akses login API ke primary,
dan penolakan kedua koneksi tanpa TLS. Pengujian terpisah menjalankan
`ensure_replica_slot` dua kali melalui asyncpg pada DB sementara dan lulus.
Lima uji `tests.test_receipt_stack`, Ruff dan sintaks shell lulus.
Belum ada verifikasi jaringan fisik atau trafik produksi.
