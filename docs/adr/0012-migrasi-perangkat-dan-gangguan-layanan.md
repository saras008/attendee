# Terapkan pengikatan bertahap dan batasi pengecualian saat gangguan

Penerapan serentak berisiko menghambat pencatatan kehadiran pada awal shift. Rilis backend yang kompatibel dengan aplikasi lama, amati kompatibilitas dan integritas perangkat, lalu uji pada organisasi dan kantor terpilih. Berikan masa transisi 14 hari untuk pendaftaran terverifikasi sebelum menolak instalasi yang belum terdaftar dan menghentikan autentikasi berbasis UUID saja.

UUID lama tidak otomatis memperoleh status tepercaya. Setiap instalasi wajib membuktikan penguasaan kunci.

## Gangguan layanan eksternal

Hanya Super Admin berwenang yang dapat mengaktifkan pengecualian khusus layanan yang terganggu. Catat alasan dan aktivasi dalam log audit, batasi setiap aktivasi hingga empat jam, lalu akhiri secara otomatis. Tanda tangan perangkat terdaftar, verifikasi identitas, dan aturan lokasi yang berlaku tetap wajib. Tandai setiap catatan kehadiran terdampak untuk ditinjau. Jangan sediakan sakelar untuk menonaktifkan seluruh pemeriksaan.
