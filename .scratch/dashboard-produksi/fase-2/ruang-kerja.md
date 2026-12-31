# Pelimpahan dan pengalaman dashboard

31 Desember 2026 · Salinan kerja berbasis 0bab090 · Peninjauan lokal oleh Codex, data sintetis · [Urutan Fase 2](persiapan.md)

## 24 · Pelimpahan sementara

Sebelumnya penggantian atasan mengubah hubungan pelaporan. Hak sementara sekarang berdiri sendiri. Di tombol Preferensi dan pelimpahan, pemberi memilih lokasi, ID akun penerima, waktu mulai, waktu akhir dan alasan. Waktu perangkat dikirim sebagai waktu absolut. Penerima dapat menyalin ID sendiri dari panel. HR organisasi atau Super Admin dalam organisasi yang sama harus menyetujui. Pemberi dan penerima tidak bisa menyetujui meski mempunyai beberapa peran.

[API ruang kerja](../../../app/api/v1/endpoints/workspace.py) membatasi tindakan pada membaca nama lokasi, jumlah personel dan jumlah hadir hari ini. Tidak ada perubahan peran, akses ke daftar individu, ekspor, atau tindakan tulis atas nama orang lain. Hanya kewenangan asli HR, Super Admin atau admin lokasi terkait yang dapat menjadi dasar permintaan. Setiap pembacaan memeriksa ulang akun, organisasi, lokasi, kewenangan pemberi serta penyetuju, identitas penerima dan periode mulai inklusif hingga akhir eksklusif. Pihak terkait dan peninjau bisa mencabut. Kunci baris menyerialkan persetujuan, baca dan pencabutan. Audit menyimpan tindakan dan identitas tanpa teks alasan. [Tinjauan harian](../../../app/services/employment_review.py) menandai pelimpahan kedaluwarsa. Batas waktu berlaku tanpa menunggu pekerjaan harian.

[Regresi API](../../../tests/test_workspace.py) mencakup organisasi asing, persetujuan sendiri, percobaan meneruskan akses, belum disetujui, detik akhir, pencabutan dengan token sama, pencabutan hak asli pemberi dan isolasi preferensi. Durasi maksimum serta perluasan jenis tindakan belum ditetapkan. Jangan menganggap kewenangan ini berlaku pada persetujuan cuti, perubahan data atau keuangan.

## 15 · Navigasi

[Sidebar](../../../frontend/src/components/layout/app-shell.tsx) mengelompokkan hasil menu yang sudah ditapis menurut izin dan fitur aktif. Bagian kosong disembunyikan. Mode ringkas tetap menyediakan anak menu. Dialog seluler mengelola fokus dan Escape. Ada pintasan ke konten utama. [Proxy](../../../frontend/src/proxy.ts) mengarahkan /users ke /settings, /audit-logs ke /audit, /driver/dashboard ke /driver/monitor dan /site-client ke /offices. Sebelumnya tiga rute membuang konteks dan satu meneruskan semua parameter. [Daftar parameter](../../../frontend/src/lib/workspace.ts) mempertahankan nomor halaman, ukuran yang didukung dan tanggal berformat ISO. Hak di tujuan tetap diperiksa. Filter bebas dan pengenal organisasi tidak disalin.

## 16 · Daftar dan kondisi halaman

[Kontrol bersama](../../../frontend/src/components/shared/list-controls.tsx) digunakan untuk lokasi dan log audit. Pengurutan terjadi sebelum paginasi 10, 25, 50 atau 100. [Tabel bersama](../../../frontend/src/components/shared/data-table.tsx) memakai kepala tetap, baris interaktif menerima Enter atau spasi. [Lokasi](<../../../frontend/src/app/(portal)/offices/page.tsx>) memisahkan 503 dari tanpa data dan hasil filter kosong. Larangan akses menyembunyikan data lama, kegagalan pembaruan diberi peringatan dan kegagalan daftar PIC muncul dalam formulir. [Versi lokasi](../../../app/site_clients/service.py) dibandingkan sesudah penguncian sebelum menulis. Perubahan jumlah kehadiran tidak memicu konflik. Uji dua penyimpanan dari versi yang sama menghasilkan 200 lalu 409 dan mempertahankan data pertama.

Cakupan pemeriksaan adalah komponen bersama, lokasi dan audit. Belum semua tabel khusus bermigrasi. Klien API lama yang tidak mengirim expected_version masih dapat menulis tanpa pemeriksaan versi. Tidak ada izin baru untuk seleksi massal atau ekspor. Uji beban direktori besar masih diperlukan karena perhitungan ringkasan lokasi membaca seluruh cakupan sebelum memotong halaman.

## 17 · Preferensi

[Panel ruang kerja](../../../frontend/src/components/layout/workspace.tsx) menyimpan favorit, halaman awal saat login tanpa tujuan eksplisit, lokasi, filter kontrak, wilayah pada tabel, kepadatan, urutan cuti dan aktivitas serta pemberitahuan pelimpahan. Bahasa bawaan Indonesia. Preferensi terikat akun dan organisasi. Versi usang menghasilkan 409. Lokasi yang sudah tidak sah dihapus saat preferensi dibaca atau ditulis. Halaman dan favorit dipilih dari navigasi yang masih sah. [Filter ringkasan](../../../frontend/src/lib/dashboard-context.ts) di peramban dipisah menurut pengguna dan cakupan. Alarm kritis berada di luar pilihan tersebut. Pengaturan ini tidak mengirim notifikasi eksternal.

## Bukti, batas dan pemulihan

[Uji Chromium](../../../frontend/e2e/workspace.spec.ts) menggunakan API sintetis. Uji pada 360, 768 dan 1440 piksel memeriksa keyboard, fokus kembali, izin terbatas, alarm, penghapusan favorit terlarang dan 503. Pengalihan diuji lewat respons HTTP. Pemeriksaan nama dan peran aksesibilitas otomatis belum mencakup sesi manual dengan VoiceOver atau NVDA. [Uji unit](../../../frontend/src/lib/workspace.test.ts) juga menolak tujuan yang tidak ada di menu. Pengujian API dilakukan terpisah pada PostGIS sementara. Belum ada uji terpadu dengan akun pilot.

[Migrasi 0104](../../../migrations/versions/0104_dashboard.py) mengikuti 0103_mobile_revisions. Upgrade, downgrade ke 0103, upgrade ulang dan bootstrap terverifikasi di basis data sementara pada saat 0104 menjadi head. Revisi dukungan 0105 yang muncul kemudian berada di luar uji itu. Jika terjadi masalah, hentikan permintaan baru, cabut pelimpahan, pertahankan audit dan pulihkan aplikasi. Cadangkan kedua tabel sebelum downgrade karena data pelimpahan dan preferensi akan hilang. Periksa dahulu revisi lanjutan yang bergantung pada 0104. Tidak ada perubahan pada database pengembangan atau produksi.

Hasil akhir lokal mencakup 27 uji API dan layanan dalam test_workspace, test_audit, test_site_clients_api dan test_employment, 233 uji Vitest, 10 uji Chromium untuk login, ringkasan dan ruang kerja, pemeriksaan tipe TypeScript serta ESLint terfokus. Semua lulus. Pengalihan empat URL diuji ulang setelah halaman perantara dihapus. Dua peringatan deprekasi pytest-asyncio masih muncul. Pilot dan produksi ditahan.
