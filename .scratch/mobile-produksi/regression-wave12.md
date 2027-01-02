# Regresi gelombang 12

Pengujian memakai data sintetis. [Peluncur](../../scripts/mobile-regression.sh) membuat PostGIS sementara dengan penanda khusus melalui [skrip isolasi](../../scripts/test-isolated.sh). Tidak ada akses ke DNS publik, akun nyata atau ponsel. Cakupan backend mengikuti fungsi mobile dan keamanan terkait. Beberapa skenario sengaja diulang pada lebih dari satu jalur sehingga jumlahnya tidak dijumlahkan.

## Kontrak dan isolasi

- [Pemeriksaan OpenAPI](../../scripts/mobile_api_contract.py) terpasang di jalur checks. Nama dalam objek bersarang atau parameter URL tidak lagi memenuhi kolom wajib di luar objek tersebut. [Kasus uji](../../scripts/test_mobile_api_contract.py) membuktikan perbaikan. Pemeriksaan statis mencakup literal yang dikenali. DTO dinamis, spread dan semua nilai bisnis tetap perlu uji integrasi.
- [Uji Dart ke Python](../../scripts/test_pilot_history_contract.py) menggunakan formatter staging dan skema pekerja yang sebenarnya. Satu percobaan timeout diikuti satu pengiriman berhasil. UUID transaksi cocok dengan hasil server, waktu koneksi pulih muncul satu kali, kunci asli tidak diekspor dan nilai diagnostik tidak dibuat-buat.
- Jalur boundaries menambahkan pemisahan tenant, sesi, konfigurasi, push, perubahan peran, URL unggahan sementara dan kompatibilitas waktu. Jalur unit menjalankan tes pemantauan berulang dan pemeriksaan simbol native.
- Empat pemanggilan awal sempat gagal di shell setelah pytest lulus karena peluncur berubah selama proses berjalan. Peluncur kini membaca skrip isolasi utuh saat memulai tiap rangkaian dan keluar bersama hasilnya.

## Reproduksi

Dari akar proyek, gunakan `bash scripts/mobile-regression.sh all` dengan dependensi lokal dan Chromium Playwright tersedia. Pemeriksaan lengkap web dijalankan terpisah dari direktori frontend dengan `npm test -- --maxWorkers=3` dan `npm run typecheck`. Untuk kontrak riwayat gunakan `.venv/bin/python -m unittest scripts.test_pilot_history_contract` dengan paket Flutter sudah tersedia.

## Hasil lokal

| Lingkup | Hasil |
|---|---|
| Web | 310 tes lulus pada 72 berkas. TypeScript lulus. |
| Android | 322 tes Flutter lulus dan analyzer bersih. Tes terpisah helper segmen lulus 3 kasus. [Pasangan build sintetis](crash-wave12.md) lulus pemeriksaan ketiga ABI. |
| Kontrak | 90 deklarasi dan 141 pasangan metode serta jalur sesuai OpenAPI lokal. Pengujian lintas bahasa lulus. |
| Integrasi | 29 kasus termasuk login bootstrap, sinkronisasi, kesehatan, pembaruan, pemantauan dan sumber data PostGIS lulus. |
| Kapasitas | [Uji HTTP](capacity-wave12.md) lulus di pytest. Peluncur gagal sesudah pytest karena skrip berubah. Pengulangan peluncur terfokus lulus, tanpa pengulangan beban penuh. |
| Pengulangan akhir | Backend 37, boundaries 34 dan kelima peran 13 kasus lulus. Bersama integrasi, keempat pemanggilan yang terganggu telah diulang dan keluar dengan kode 0. |
| Unit dan checks | Unit 96 + 5 + 4 + 1 + 2 tes lulus. Pemeriksaan startup dan kontrak 2 + 19 tes lulus. |
| Login web | 20 tes keamanan dan passkey lulus pada origin staging sintetis. Skenario Chromium juga lulus terpisah dengan origin domain yang direncanakan. |

## Login pertama

[Uji Chromium](../../tests/test_web_passkey_browser.py) membuat admin dari bootstrap pada database kosong, menolak fallback TOTP yang tidak diizinkan, mendaftarkan passkey virtual, mengulang bootstrap dengan sandi awal berbeda, menguji sandi asli dan passkey, menolak pemakaian ulang bukti dan memeriksa identitas melalui profil. Untuk mengulang termasuk rangkaian keamanan web jalankan dari akar proyek.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --passkey-browser https://attendance.griyaresikmandiri.com
```

Navigasi Chromium dicegat lokal, FastAPI memakai TestClient. Skenario domain hanya mengulang tes browser. DNS, TLS, proxy, BFF produksi, autentikator fisik dan server produksi belum diverifikasi. Uji bootstrap ulang tidak memulai ulang mesin.
