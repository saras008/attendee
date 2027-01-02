# Gelombang 12 · HAProxy dan failover web

Jalankan `sh scripts/test-cluster-lb.sh --burst-1000` dari akar proyek. Pengujian membuat jaringan Docker internal, dua web sintetis, HAProxy 3.2 dengan konfigurasi klaster, satu pembangkit beban, dan sertifikat sementara. Tidak ada port host, data pengguna, API aplikasi atau database. Pemeriksaan kesehatan memakai handler web proyek dengan respons API sintetis. Jalur izin mengembalikan nama web sintetis. Uji ini hanya mengukur proxy dan web pengganti pada satu mesin. Kapasitas API dan dua server staging tetap harus dibuktikan terpisah.

Klien memverifikasi sertifikat, nama host, TLS 1.2 atau 1.3, HSTS dan header keamanan. Nama sertifikat salah harus gagal, Host salah harus ditolak, dan akses langsung ke API serta pemeriksaan kesehatan harus ditutup. Jalur khusus primary wajib memberi 503 jika primary tidak tersedia. Saat kedua node ditandai tidak sehat, seluruh permintaan biasa juga harus menghasilkan 503.

Setelah setiap perubahan, klien mencatat respons probe sampai enam permintaan biasa dan pemeriksaan jalur khusus menunjukkan tujuan yang diharapkan. Waktu probe dimulai ketika proses klien mulai menguji, sehingga tidak sama dengan waktu pemulihan layanan penuh. Klien kemudian membuka 1.000 koneksi HTTPS, memeriksa respons pemanasan dan mengirim satu permintaan terukur per koneksi secara serentak. P95 dihitung dari awal pengiriman hingga tiap respons selesai, tanpa negosiasi TLS awal. Uji memverifikasi penggunaan ulang socket. Tidak ada pengukuran jumlah permintaan yang aktif serentak di aplikasi.

Mode standar memeriksa fungsi perutean. Mode lonjakan mengembalikan kode 3 jika p95 melebihi satu detik atau probe biasa mendapati kegagalan saat primary dihentikan mendadak. Kegagalan validasi dan respons salah pada lonjakan menghentikan uji. Probe startup dan kondisi dua node gagal sengaja dipisahkan dari target layanan satu node.

## Pengukuran lokal

| Kondisi setelah pemeriksaan kesehatan | P95 awal (ms) | P95 ulang (ms) | Primary / secondary per lonjakan |
|---|---:|---:|---:|
| Keduanya aktif | 422 | 828 | 500 / 500 |
| Secondary tidak sehat | 1.061 | 585 | 1.000 / 0 |
| Secondary kembali, primary belum sehat | 768 | 694 | 0 / 1.000 |
| Keduanya kembali | 389 | 717 | 500 / 500 |
| Primary berhenti mendadak, trafik sudah beralih | 346 | 590 | 0 / 1.000 |

Seluruh 10.000 permintaan terukur sesudah perutean stabil berhasil. Uji awal berbagi host dengan latihan database. Pengulangan dilakukan setelah latihan database selesai. P95 terburuk pada pengulangan 828 ms.

**Failover tanpa galat belum tercapai.** Setelah primary berhenti mendadak, uji awal mendapati empat HTTP 503 dari 18 probe biasa selama 16,383 detik. Pengulangan mendapati tiga HTTP 503 dari 12 probe selama 13,071 detik. Uji kedua keluar dengan kode 3 meski semua lonjakan stabil lulus. HAProxy memeriksa kesehatan setiap lima detik dengan dua kegagalan berturut-turut. Verifikasi pengalihan trafik dan waktu drain di staging sebelum pemeliharaan. Jangan mengulang operasi tulis secara otomatis.

## Sesudah perubahan pengalihan koneksi

Pada backend dashboard saja, HAProxy dapat mencoba satu koneksi ke server lain jika koneksi awal gagal sebelum permintaan dikirim. Jalur khusus primary tetap tanpa pengulangan. Tidak ada pengulangan respons 5xx ataupun transaksi aplikasi.

1. Uji ulang pertama memberi p95 497, 715, 650, 933 dan 6.453 ms. Seluruh respons terukur berhasil tetapi ambang p95 gagal. Enam probe saat primary berhenti menuju secondary dalam pengamatan 12,216 detik.
2. Percobaan berikutnya berhenti pada lonjakan pertama dengan dua galat dari 1.000 dan p95 4.679 ms.
3. Pengulangan terakhir lulus dengan 5.000 respons berhasil, p95 308, 277, 264, 295 dan 264 ms. Enam probe biasa setelah primary berhenti mencapai secondary, jendela pengamatan 12,895 detik. Kode keluar nol.

Keberhasilan terakhir tidak membatalkan kegagalan sebelumnya. Skrip memisahkan kondisi kedua backend tidak tersedia dan penolakan jalur khusus primary. Sampel kecil probe transisi tidak mewakili 1.000 transaksi web simultan selama failover. Hasil ini memakai HAProxy 3.2 dalam Docker dengan web tiruan. Profil API lengkap memakai HAProxy 3.5.2 lokal dengan konfigurasi uji tersendiri.
