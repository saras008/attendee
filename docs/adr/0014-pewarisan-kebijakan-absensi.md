# Wariskan kebijakan absensi per aturan

Agar HR dapat menyesuaikan satu aturan tanpa menyalin seluruh kebijakan, server memilih nilai setiap aturan dari jabatan di lokasi kerja, lalu lokasi kerja, lalu organisasi. Portal menampilkan sumber tiap nilai agar HR dapat menelusuri dampak perubahan. Versi awal tidak menyediakan pengecualian individu agar cakupan tetap mudah diawasi.

Tab Kebijakan Absensi memusatkan aturan lokasi dan GPS, verifikasi wajah dan keaktifan wajah, waktu masuk dan keluar, toleransi keterlambatan dan pulang awal, absensi luring, pelanggaran, persetujuan, serta masa berlaku. Batas keamanan perangkat tetap mengikuti [ADR 0011](0011-kebijakan-perangkat-dan-mode-kios.md).

Super Admin mengatur batas keamanan platform. HR Admin membuat, mengubah, dan mengaktifkan kebijakan dalam organisasinya. Supervisor dapat melihat aturan lokasi yang menjadi tanggung jawabnya. Personel dapat melihat aturan sendiri melalui aplikasi seluler. Server membatasi akses sesuai kewenangan dan mencatat setiap perubahan dalam log audit.

## Lokasi dan verifikasi

Lokasi kerja menentukan titik koordinat. Kebijakan absensi efektif menentukan radius agar perubahan aturan di satu lokasi tidak tertimpa pengaturan koordinat. HR dapat memilih mode ketat (tolak di luar radius, bawaan), fleksibel (perlu persetujuan di luar radius), atau bebas lokasi untuk kebutuhan operasional tertentu. Nilai awal yang dapat diatur adalah radius 100 meter, batas akurasi GPS 50 meter, usia data GPS maksimal 30 detik, dan deteksi lokasi palsu aktif.

Untuk masuk dan pulang, HR dapat memilih tingkat dasar (swafoto sebagai bukti), standar (pencocokan wajah), atau tinggi (pencocokan dan pemeriksaan keaktifan wajah) sesuai batas keamanan platform. Tingkat tinggi menjadi bawaan. Setelah tiga percobaan gagal, terapkan jeda sementara. Personel dapat meminta bantuan supervisor untuk memverifikasi identitas dan mengajukan kehadiran darurat dengan bukti. HR memberikan persetujuan independen. Catat seluruh proses dalam log audit.

## Kehadiran luring

HR dapat mengaktifkan kehadiran luring untuk lokasi dengan konektivitas buruk. Fitur ini nonaktif secara bawaan. Sesuai [ADR 0010](0010-pencabutan-akses-dan-kehadiran-luring.md), perangkat terdaftar dan terverifikasi harus memperoleh izin sekali pakai sebelum terputus. Bukti wajib dikirim dalam 24 jam sejak kejadian atau lebih cepat jika organisasi memperketat batasnya. Setiap pengajuan wajib ditinjau setelah sinkronisasi. Kios selalu memerlukan koneksi.

Jika bukti belum diterima dan izin luring masih berlaku, tampilkan **Menunggu Sinkronisasi**. Setelah bukti diterima, gunakan **Perlu tinjauan**. Penetapan alpa hanya boleh dipertimbangkan setelah batas sinkronisasi terlewati, seluruh peninjauan terkait selesai, dan syarat [ADR 0005](0005-akses-dan-periode-laporan.md) terpenuhi.
