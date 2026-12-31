# Wajibkan dua faktor untuk dashboard dan portal klien

Untuk melindungi akses operasional dan laporan lintas organisasi, kebijakan ini memperluas [ADR 0007](0007-perangkat-kehadiran-dan-akses-web.md) ke semua peran yang boleh masuk web. Kewajiban berlaku di setiap organisasi tanpa pilihan untuk menonaktifkannya.

Super Admin, HR Admin, Office Admin, BUJP Admin, Supervisor, Auditor, Korlap dan Squad Leader masuk melalui dashboard sesuai izin masing-masing. Client Viewer hanya masuk ke portal klien. Employee saja tidak memberikan akses web. Login dan absensi seluler tetap mengikuti kebijakan yang ada.

Pada login web berikutnya, pengguna yang belum memiliki faktor kedua harus menyelesaikan pendaftaran sebelum mendapat akses. Setelah kata sandi, metode utama adalah passkey dengan alternatif kode aplikasi autentikator. Super Admin wajib menggunakan passkey agar tetap tahan phishing. Kode pemulihan disediakan untuk pemulihan akses web.

Karena berkas dapat disimpan di luar portal, Client Viewer wajib menjalani verifikasi ulang ekspor untuk laporan sensitif. Pemeriksaan ini tidak memperluas izin melihat atau mengekspor dalam [ADR 0005](0005-akses-dan-periode-laporan.md).
