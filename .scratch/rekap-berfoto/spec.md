# Rekap kehadiran berfoto untuk penagihan

Spesifikasi final Q1–Q34 berdasarkan [ADR 0026](../../docs/adr/0026-rekap-berfoto-untuk-penagihan.md). Matriks peran, aturan isi PDF, distribusi, retensi dan batas operasi mengikuti ADR tersebut.

## Alur pengguna

1. Dari Rekap, pilih klien, satu lokasi, satu atau semua jenis layanan, minggu atau bulan dan DRAFT atau FINAL. Perlihatkan hanya opsi dalam wewenang pengguna.
2. Sebelum pembuatan, tampilkan cakupan yang diizinkan, jumlah personel unik, penugasan, kelengkapan foto dan perkiraan ukuran. Minta konfirmasi atas pengecualian kontrak dan kekurangan bukti. Blokir jika cakupan kosong.
3. Masukkan permintaan ke antrean. Riwayat menampilkan progres, pembatalan, kegagalan dan tindakan sesuai ADR. Saat perlu konfirmasi, tampilkan kekurangan baru sebelum melanjutkan. Konfirmasi lama tidak mencakup kekurangan baru.
4. Setelah notifikasi siap, tampilkan setiap bagian ZIP, ukuran, masa berlaku, tombol unduh dan akses kata sandi. Admin menyerahkan FINAL dan kata sandi melalui saluran berbeda. DRAFT hanya untuk pemeriksaan internal.

## Tahapan implementasi

1. Tambahkan migrasi izin kontrak dan ekspor berfoto serta metadata pekerjaan, bagian ZIP, revisi dan audit. Gunakan pemeriksaan server pada permintaan, pemrosesan, publikasi, unduhan dan akses kata sandi. Batalkan akses bila izin berubah. Pertahankan alur ekspor biasa.
2. Buat thumbnail privat di latar belakang dengan masa berlaku absolut dari foto sumber. Uji ukuran 30–50 KB dan keterbacaan nama, GPS, waktu serta nomor bukti pada cetakan A4. Bedakan foto yang belum memiliki thumbnail dari foto yang hilang.
3. Adaptasi antrean di app/phase6/report_files.py. Batasi konkurensi lintas proses, cegah duplikasi permintaan identik dan perbarui sewa pekerjaan panjang. Proses PDF bertahap. Simpan ZIP privat di R2 dan hanya metadata di basis data. Lindungi kata sandi dengan enkripsi terpisah dan hapus bersama arsip.
4. Buat ringkasan keseluruhan dan per PDF. Ukur ZIP sesudah enkripsi, pecah kelompok bila melebihi 250 MB dan jangan potong satu PDF antararsip. Pastikan tiap bagian dapat dibuka sendiri. Hapus hasil sementara saat gagal, dibatalkan atau kedaluwarsa.
5. Hubungkan Riwayat Ekspor, notifikasi, autentikasi ulang dan verifikasi QR. Pastikan QR FINAL hanya menunjukkan status dokumen. Uji pencabutan dan revisi.

## Uji penerimaan

Gunakan data sintetis, penyimpanan uji dan basis data terisolasi. Jangan menjalankan fixture destruktif pada basis data pengembangan atau produksi.

- Uji setiap peran, kontrak campuran, perpindahan lokasi, pencabutan izin saat proses dan permintaan lintas organisasi. Pastikan data yang dikecualikan tidak masuk ringkasan, foto, ZIP atau notifikasi.
- Uji minggu lintas bulan, shift malam, dua penugasan sehari, foto kedaluwarsa, revisi FINAL dan cetak ulang. Cocokkan total dengan rekap resmi. Pastikan DRAFT tanpa QR.
- Simulasikan gangguan R2, tiga percobaan ulang, konfirmasi, pembatalan, worker mati dan permintaan ganda. Pastikan tidak ada ZIP parsial berstatus siap.
- Uji batas 250 MB setelah enkripsi, kata sandi berbeda, akses ulang, kedaluwarsa sebelum 24 jam dan penghapusan salinan kecil bersama sumber. Periksa kompatibilitas perangkat penerima.
- Bandingkan latensi p95 dan tingkat kesalahan API absensi tanpa ekspor, dengan satu ekspor, lalu dua organisasi bersamaan. Gunakan 500 personel × 26 hari × 2 foto = 26.000 foto per ekspor. Ukur RAM puncak, CPU, ruang sementara, waktu antre, durasi, operasi dan byte R2 serta penggunaan ulang ZIP. Sesuaikan batas worker berdasarkan hasil sebelum peluncuran.
