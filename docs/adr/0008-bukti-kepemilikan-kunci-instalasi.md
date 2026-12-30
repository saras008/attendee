# Buktikan kepemilikan kunci instalasi Android

UUID acak mengenali instalasi, tetapi salinannya tidak membuktikan penguasaan kunci. Untuk operasi sensitif, server memeriksa tanda tangan atas tantangan sekali pakai menggunakan kunci publik terdaftar. Kunci privat yang tidak dapat diekspor disimpan di Android Keystore, dengan prioritas pada perlindungan perangkat keras dan pemantauan risiko tambahan bila hanya perlindungan perangkat lunak yang tersedia agar perangkat lama tetap dapat digunakan, termasuk Android 7.0 jika memungkinkan.

## Konsekuensi

- Instalasi ulang atau hilangnya kunci memerlukan pendaftaran ulang melalui pemulihan terverifikasi. UUID lama tidak cukup untuk memulihkan akses.
- Batasi metadata perangkat dan hindari IMEI, nomor seri, alamat MAC, serta sidik perangkat invasif. Batas satu personel berlaku pada instalasi dan tidak menjamin pengenalan ponsel fisik setelah instalasi ulang atau pengaturan ulang pabrik.
- Terapkan Google Play Integrity bertahap. Amati hasil tanpa memblokir, lalu tandai risiko untuk ditinjau. Berikutnya blokir aplikasi yang terbukti dimodifikasi dan emulator tanpa izin. Ukur kompatibilitas perangkat pengguna sebelum memperketat persyaratan lebih lanjut.
