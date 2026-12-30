# Pertahankan versi kebijakan dan tinjau perubahan berisiko

Perubahan kebijakan aktif menghasilkan versi baru dengan kode tetap, nomor otomatis, dan alasan wajib agar HR dapat membandingkan versi dan menelusuri aturan yang mendasari kehadiran. Catatan terdahulu tetap mengacu pada versi aslinya. Penugasan yang sudah dimulai mengikuti [ADR 0015](0015-waktu-absensi-dan-lembur.md).

## Siklus hidup

Draf dapat disunting. Versi yang telah disahkan untuk masa mendatang berstatus Terjadwal. Status berubah otomatis menjadi Aktif saat masa berlaku dimulai dan Berakhir setelah hari terakhir. Versi yang disimpan sebagai arsip berstatus Diarsipkan. Hanya draf yang belum pernah berlaku boleh dihapus. Versi yang pernah aktif tetap tersimpan dan hanya dapat diarsipkan.

Tanggal mulai wajib dan tanggal akhir opsional. Hari terakhir termasuk dalam masa berlaku. Pada cakupan yang sama, server mencegah dua versi atau kebijakan berlaku bersamaan. Saat terjadi konflik, tampilkan pilihan untuk menyesuaikan tanggal, menjadikan versi pengganti, atau menyimpan draf. Setelah HR mengonfirmasi penggantian dan persetujuan yang diperlukan terpenuhi, akhiri versi lama sehari sebelum versi baru mulai berlaku.

## Kesinambungan aturan

Setiap organisasi wajib memiliki tepat satu kebijakan dasar aktif. Kebijakan dasar berlaku tanpa batas hingga pengganti disahkan. Hanya saat pengesahan pengganti, sistem menetapkan akhir versi lama sehari sebelum versi baru mulai berlaku. Cegah penonaktifan tanpa pengganti. Untuk kebijakan bertanggal akhir, beri peringatan 30, 14, 7, dan 1 hari sebelum berakhir. Ketika kebijakan lokasi berakhir tanpa pengganti, aturan lokasi kembali mengikuti kebijakan organisasi sesuai [ADR 0014](0014-pewarisan-kebijakan-absensi.md). Tampilkan lokasi terdampak sebelum HR mengonfirmasi perubahan.

## Persetujuan

HR dapat langsung mengesahkan perubahan nama, deskripsi, toleransi waktu, dan pengetatan validasi. Memperbesar radius, menurunkan tingkat verifikasi wajah, mengaktifkan kehadiran luring, atau mengizinkan bebas lokasi memerlukan persetujuan kedua dari administrator berwenang yang berbeda dari pengaju.

Status persetujuan dicatat terpisah dari status kebijakan. Nilainya adalah Belum diajukan, Menunggu persetujuan, Disetujui, Ditolak, atau Dibatalkan. Versi yang memerlukan persetujuan kedua tetap berupa draf selama menunggu keputusan. Versi aktif terus berlaku selama penggantinya belum disahkan dan belum mulai berlaku.
