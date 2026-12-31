# Tiket 07 · Pusat keamanan dashboard

31 Desember 2026 · Salinan kerja 0bab090 dengan perubahan lokal. Uji sintetis oleh Codex. [Tiket](../issues/07-security.md) · [Layanan](../../../app/services/security_center.py) · [Panel](../../../frontend/src/components/settings/security-center.tsx) · [Uji API](../../../tests/test_web_security.py) · [Uji antarmuka](../../../frontend/src/components/settings/browser-sessions.test.tsx)

## Alur

Sebelumnya pengelolaan sesi hanya membuka daftar peramban. Buka menu profil → Pusat keamanan. Tab Peramban dan sesi mempertahankan kontrol pencabutan sesi, kepercayaan peramban, monitor dan logout semua perangkat. Tab Akses dan peringatan menunjukkan peran efektif di organisasi asal, faktor yang dipakai, jumlah perangkat pribadi aktif, pemberitahuan tertunda dan ketersediaan kode pemulihan. Pengguna yang kehilangan akses mengikuti jalur pemulihan saat login. Tidak ada penerbitan kode baru dari panel ini.

Riwayat pribadi menampilkan tindakan sendiri dan tindakan terhadap akun sendiri. Super Admin dan HR dengan hak penuh di organisasi asal dapat memilih Tinjau organisasi serta membuka pengaturan perangkat, hak akses dan MFA. Server menentukan organisasi dari akun. Parameter organisasi asing tidak memperluas cakupan. Peninjauan organisasi mencatat security.timeline_read. Kontrol mutasi tetap menggunakan alur dan pemeriksaan lama.

## Batas tampilan dan verifikasi

Keputusan tampilan lokal membatasi riwayat pada 30 kejadian terbaru selama 30 hari. Ini tidak mengubah retensi. Tindakan terkait mengelompokkan sumber daya yang sama dalam hasil berizin. Referensi audit mengarah ke ID kejadian untuk penelusuran internal. Server tidak mengirim ID sesi, alamat IP, data sebelum atau sesudah tindakan, kredensial atau kode pemulihan. Tab organisasi tidak menampilkan hitungan perangkat seluruh organisasi. Ringkasan akun pribadi tetap milik pengguna aktif.

Uji backend mencakup organisasi asing, peran HR yang dicabut, filter peristiwa, audit pembacaan organisasi, penolakan sesi kedaluwarsa, lingkup tidak sah dan penolakan saat monitor aktif. Uji UI mencakup pemisahan tab, peringatan, tindakan terkait dan pembatasan pengguna biasa. Seluruh 208 uji frontend, pemeriksaan tipe dan ESLint pada berkas yang diubah lulus.

Untuk mengulangi, jalankan `scripts/test-isolated.sh tests/test_web_security.py tests/test_device_replacements.py` di root dan `npm test` serta `npm run typecheck` di frontend. Tidak ada perubahan skema khusus panel. Jika terjadi ketidaksesuaian hak akses, hentikan endpoint dan kembalikan menu ke daftar sesi. Pertahankan pembatasan tiket 06, faktor terdaftar dan audit. Pengiriman eksternal, perangkat nyata, UAT dan persetujuan rilis belum dilakukan.

Hasil backend tiket 07 terdiri dari tiga uji terfokus dan sembilan regresi yang lulus. Regresi mencakup empat skenario penggantian perangkat, sesi browser, pengelolaan MFA oleh HR, logout lintas perangkat, pemulihan Super Admin dan antrean pemberitahuan. Empat uji RLS [tiket 05](gelombang-rls.md) dijalankan terpisah.
