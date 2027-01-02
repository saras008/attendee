# Gelombang 11 · Dua kelompok API di belakang load balancer TLS

**Tahan rilis untuk target p95 satu detik.** Simulasi lokal memakai dua kelompok Uvicorn pada satu Mac dan proxy TLS Node.js terpisah. Klien membuka koneksi sebelum penghitung latensi dimulai. Permintaan terdiri dari 70% riwayat pribadi, 20% dashboard dan 10% portal. Setiap tingkat diuji dua kali. [Prosedur](../../../docs/PERFORMANCE_TESTING.md) dan [hasil per rute](w11-results.csv) mencakup protokol serta batas pengukuran.

## Perubahan

- [PostgreSQL](w11-sql.md) membaca kolom riwayat yang diperlukan dalam satu proyeksi dan menghitung total dengan fungsi jendela.
- API memvalidasi proyeksi dan detail tambahan sekaligus melalui skema respons. Pengujian memastikan metadata kebijakan dan verifikasi tidak ikut dikirim.
- [Agregasi dashboard](w11-dashboard.md) menggabungkan kueri lingkup serta penghitungan pegawai dan lokasi.
- [Redis](w11-redis.md) menggabungkan pembacaan agregat serentak dengan kunci sama setelah pemeriksaan akses independen. Cache produksi tetap nonaktif secara bawaan.

## Pengukuran 1.000 serentak

| Worker per kelompok | P95 pertama | P95 kedua | P95 antrean worker tertinggi per putaran | HTTP 200 |
|---:|---:|---:|---:|---:|
| 2 | 7,14 dtk | 6,27 dtk | 6,79 / 5,81 dtk | 2.000/2.000 |
| 3 | 10,43 dtk | 10,61 dtk | 9,74 / 10,54 dtk | 2.000/2.000 |
| 4 | 7,24 dtk | 7,50 dtk | 7,02 / 7,21 dtk | 2.000/2.000 |

Ketiga profil menyelesaikan 15.600 permintaan terukur tanpa galat HTTP. Seluruh 30 lonjakan mencapai overlap dan pembagian sama rata. Enam lonjakan 1.000 terbagi 500/500. Sebelum ketiga profil tersebut, satu percobaan pemanasan dihentikan saat mesin sangat sibuk. Dari 20 permintaan, empat mendapat 503. Hasil percobaan itu ada pada baris overload di CSV. P95 hanya dihitung dari respons sukses.

Saat p95 gabungan 6,27 detik, p95 riwayat 6,25 detik, dashboard 6,36 detik dan portal 6,08 detik. P95 antrean mencakup operasi pengambilan koneksi dari antrean SQLAlchemy dan penjadwalan. Persentil antarproses dan persentil gabungan tidak dapat dikurangkan untuk menghitung komponen latensi lain.

## Pengulangan setelah beban lain mereda

| Worker per kelompok | P95 pertama | P95 kedua | Profil CSV |
|---|---:|---:|---|
| 2 | 3,18 dtk | 3,88 dtk | repeat |
| 3 | 3,85 dtk | 2,58 dtk | repeat_lb6 |
| 4 | 7,98 dtk | 16,19 dtk | repeat_lb8 |

Pengulangan dimulai ketika kontainer uji PostGIS lain telah selesai. Pekerjaan lain kembali aktif saat pengujian empat worker. Kedua seri mencakup 31.200 respons HTTP 200 dalam 60 lonjakan terukur dengan overlap penuh. Ke-12 lonjakan 1.000 serentak gagal target per rute. Hasil terbaik mencatat 2,58 detik untuk riwayat, 2,62 detik untuk dashboard dan 2,54 detik untuk portal. P95 antrean worker tertinggi mencapai 2,41 detik. Sebanyak 5.823 perintah SQL teramati, dengan 4,32 detik CPU database dan 7,17 detik CPU API untuk satu lonjakan tersebut. Angka CPU total bukan batas bawah p95. Gunakan dua dan tiga worker hanya sebagai pembanding awal pada pengujian host fisik.

## Batas dan verifikasi

Host menjalankan pekerjaan lain selama pengukuran. Docker menyediakan dua vCPU dengan PostGIS amd64 pada ARM. Beban lain berubah selama percobaan. Pengaruh proxy, jaringan, perubahan kode dan jumlah worker tidak dapat dipisahkan dari angka ini. Jangan menetapkan spesifikasi server dari hasil tersebut. Validasi lanjutan memerlukan dua host staging terpisah dengan arsitektur native dan pembangkit beban independen. Gunakan HAProxy, Next.js, sesi web, pembatasan database, beban tulis dan skenario kehilangan satu host. Konfigurasi produksi tidak diubah.

Tes TLS lokal lulus. Dari 17 tes regresi, 16 langsung lulus dan satu lulus setelah kode kantor sintetis diperbaiki menjadi huruf kapital. Cakupan meliputi anggaran SQL, rencana eksekusi fixture, hak akses lintas organisasi, pencabutan akses, gejala gangguan Redis, serta pembatalan pembaca serentak.
