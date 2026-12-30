# Pisahkan perangkat kehadiran dari akses web

Kebijakan ini memungkinkan supervisor menggunakan laptop tanpa mencabut pendaftaran aplikasi di ponsel. Untuk mengurangi titip absen dan penyalahgunaan kredensial, setiap personel termasuk supervisor hanya boleh memiliki satu instalasi pribadi aktif per organisasi dan setiap instalasi pribadi hanya boleh terhubung ke satu personel dalam organisasi tersebut. Pendaftaran pertama dan penggantian perangkat memerlukan verifikasi identitas tambahan.

## Konsekuensi

- Server wajib memeriksa sesi aktif, perangkat terdaftar, verifikasi wajah, dan lokasi jika disyaratkan untuk pencatatan kehadiran reguler. Pengecualian darurat harus tercatat dalam log audit.
- Perangkat bersama milik perusahaan memerlukan alur otorisasi tersendiri.
- Akses web HR Admin memerlukan autentikasi multifaktor dan pengelolaan peramban tepercaya. Super Admin memerlukan autentikasi multifaktor tahan phishing. Portal klien memerlukan autentikasi multifaktor dan pengelolaan sesi.
- Implementasi saat keputusan dibuat masih menggunakan satu slot untuk aplikasi dan peramban, serta mendaftarkan perangkat saat login pertama jika fitur diaktifkan.
