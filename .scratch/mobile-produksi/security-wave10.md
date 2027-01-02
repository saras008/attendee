# Gelombang 10 · autentikasi dan isolasi sesi

1 Januari 2027 WIB · basis 86b6f0a dengan perubahan lokal. Penguatan [sesi perangkat](issues/08-keamanan.md) dan kontrol web. Pengujian memakai data sintetis, API lokal dan satu PostGIS sementara. Tidak ada akses ke akun atau layanan produksi, perubahan skema, maupun perubahan format token.

## Perubahan

- [Logout dan rotasi](../../app/api/v1/auth.py) mengunci pemilik akun dalam urutan yang sama. Bila refresh lebih dahulu berhasil dan logout memakai token sebelumnya yang masih tercatat di server, logout menutup penerus aktifnya. Panggilan logout berulang tetap mengembalikan HTTP 204.
- Penutupan melalui logout dan penggunaan ulang token rotasi dibatasi oleh ID pemilik, keluarga token, jenis sesi dan identitas pengikatan atau browser yang tercatat. ID pemilik bersifat global dan ditentukan server. Langganan push seluler dilepas untuk keluarga serta pengikatan terkait. Sesi lain milik pengguna dan organisasi lain tetap terpisah.
- [Validasi akses dan refresh](../../app/core/device_sessions.py) tetap memerlukan peran web yang sah untuk akun yang sudah terdaftar MFA meski sakelar kewajiban umum dimatikan. Sesi administrasi yang wajib MFA ditolak jika waktu verifikasi tidak ada atau di masa depan. Mode monitor agregat sengaja mengosongkan waktu ini dan tetap memerlukan bukti baru untuk kembali ke administrasi. Batas idle, umur absolut dan permintaan verifikasi ulang untuk tindakan sensitif tetap berlaku. Jam antarnode harus sinkron.

## Verifikasi

[Tiga kasus regresi](../../tests/test_session_isolation.py) memeriksa logout setelah rotasi, penggunaan ulang refresh lama, browser lain yang tetap aktif, baris sintetis pada organisasi lain dengan ID keluarga yang sengaja sama, waktu MFA yang tidak valid dan penghapusan peran web. Urutan rotasi lalu logout diuji secara deterministik. Simulasi trafik paralel lintas node masih terbuka.

```sh
bash scripts/test-isolated.sh tests/test_session_isolation.py tests/test_web_security.py tests/test_device_sessions.py tests/test_mobile_push.py --show-capture=no -rs
```

Percobaan pertama menghasilkan 31 lulus dan satu regresi saat penyegaran mode monitor. Pemeriksaan waktu disesuaikan untuk kondisi monitor agregat yang secara sengaja menghapus penanda MFA.

**Uji ulang akhir lulus 32/32 dalam 152,63 detik**, termasuk passkey, aplikasi autentikator, pemulihan, browser, sesi perangkat, pemberitahuan push tiruan dan tiga kasus baru. Ada dua peringatan deprekasi pada TestClient dan pytest-asyncio. Ruff bersih pada device_sessions.py dan test_session_isolation.py. Berkas auth.py masih memiliki 13 temuan lint, jumlah yang sama dengan basis 86b6f0a. Tidak ada migrasi tambahan.

## Batas dan pemulihan

Pengujian tidak mencakup DNS, TLS, autentikator fisik, koneksi push eksternal atau instalasi Android. Untuk sesi yang ditolak, periksa sinkronisasi waktu dan pemberian peran yang sah, lalu lakukan autentikasi ulang. Jangan memulihkan token lama atau menonaktifkan faktor kedua. Tidak ada izin rilis dari simulasi ini.
