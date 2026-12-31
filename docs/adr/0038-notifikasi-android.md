# Gunakan FCM sebagai pemberitahuan Android dan simpan riwayat di server

Server menyimpan peristiwa dan riwayat lalu mengantrekan pemberitahuan umum melalui Firebase Cloud Messaging. Agar informasi sensitif tetap terlindungi di layar terkunci dan akses dapat diperiksa kembali, aplikasi mengambil detail dari server setelah autentikasi dan pemeriksaan kewenangan.

Pertahankan jalur pemantauan SOS langsung dari server sesuai [ADR 0029](0029-pembaruan-ringkasan.md). Pengiriman notifikasi tidak membuktikan operator menerima atau menangani SOS.
