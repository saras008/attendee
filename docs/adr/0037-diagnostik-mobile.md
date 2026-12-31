# Batasi data diagnostik Android yang dikirim ke Firebase Crashlytics

Untuk mengukur sesi bebas crash selama pilot, gunakan Firebase Crashlytics setelah pemeriksaan privasi sebelum aktivasi produksi. Pelaporan terpusat memudahkan perbandingan antarversi, tetapi melibatkan penyedia eksternal sehingga detail transaksi harus tetap di luar laporan.

Batasi konteks diagnostik pada versi aplikasi dan Android, model perangkat, jenis kesalahan, modul serta ID korelasi acak. Periksa juga data yang dikumpulkan otomatis. Jangan kirim nama personel, foto, token, koordinat aktual, biometrik atau isi transaksi sensitif.
