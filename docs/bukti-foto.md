# Watermark dan Bukti Saya

[ADR 0025](adr/0025-watermark-foto-operasional.md) memuat keputusan produk. Dokumen ini menjelaskan penerapan dan batas pengujian.

## Petugas

- Buka kamera kegiatan setelah masuk. Setujui pemberitahuan privasi, periksa tampilan, lalu pilih **Foto Ulang** atau **Gunakan Foto**. Untuk penggunaan pertama, perangkat perlu memuat kebijakan organisasi dari server. Kamera SIM dan pendaftaran wajah dikecualikan.
- Aplikasi mencatat waktu pemotretan, memakai zona waktu sesi absensi bila tersedia, dan memakai zona organisasi jika sesi tidak menyediakan zona lokasi. Akurasi GPS yang buruk dapat membuat koordinat tidak tersedia. Kegiatan wajib GPS meminta percobaan ulang.
- Buka **Riwayat Absensi → Bukti Saya**. Foto terenkripsi di perangkat pribadi terpisah dari antrean pengiriman. **Diterima Server** menyatakan penerimaan kiriman. Keputusan absensi dapat menyusul. Ketuk ringkasan penyimpanan untuk melihat penggunaan tiap kegiatan.
- Setelah keluar, tombol **Bukti Saya** di layar masuk menggunakan autentikasi lokal untuk arsip pemilik terakhir, maksimal tujuh hari setelah verifikasi server. Jika perangkat belum mengetahui pencabutan akses karena luring, perubahan berlaku setelah tersambung. Salinan di galeri atau aplikasi lain berada di luar penghapusan otomatis.
- Bila catatan tidak muncul, buka foto, isi alasan, lalu pilih **Ajukan Validasi Manual**. Draf diproses saat membuka arsip dengan koneksi aktif atau ketika pekerja latar Android berjalan. Perlihatkan foto dan nomor bukti kepada supervisor. Pengajuan mengirim identitas bukti, sesi, waktu, alasan, sidik digital dan tanda tangan jika tersedia. Gambar arsip tidak dikirim ulang dalam pengajuan manual.
- Tombol pemulihan mengambil swafoto absensi dari server pada perangkat pribadi dengan ikatan yang disetujui. Hanya bukti yang sudah tersimpan di server dan belum kedaluwarsa yang dapat dipulihkan. Pemulihan tidak mencakup foto operasional lain.
- **Minta penghapusan ke HR** membutuhkan koneksi aktif. Menghapus salinan lokal sendiri tidak menghapus objek server.

## Kompresi di HP

Kamera menghasilkan satu foto. Jalur absensi meneruskan berkas kamera tanpa watermark untuk verifikasi wajah dengan batas validasi yang sudah ada (2 MiB dan 2048 piksel). HP menggambar watermark pada salinan piksel dan menerapkan kompresor adaptif pada hasil render. Pratinjau konfirmasi dan arsip lokal menggunakan JPEG yang sama. Untuk kegiatan selain absensi, JPEG ini juga dipakai untuk pengiriman. Server tetap membuat bukti absensi dari foto tanpa watermark setelah verifikasi. Kamera registrasi wajah dan dokumen SIM tetap mengikuti jalur sebelumnya.

## Supervisor dan HR

Di **Absensi → Shift berjalan & Catatan absensi**, buka bagian **Validasi manual absensi** jika ada pengajuan dalam lingkup Anda. Cocokkan nomor bukti pada perangkat, identitas dan bukti pendukung independen. Tampilan menunjukkan sisa masa simpan selama tujuh hari terakhir. Tidak ada notifikasi dorong terjadwal. Tanda tangan mengikat sesi, nomor bukti, waktu dan sidik digital JPEG pada instalasi yang terdaftar. Tanda tangan tidak membuktikan isi adegan atau kebenaran koordinat.

Pengajuan membutuhkan satu penugasan roster yang dapat ditentukan server. Jika pengajuan cocok dengan peristiwa yang sudah ada, server menggunakan catatan tersebut. Jika belum ada, supervisor langsung melakukan pemeriksaan identitas dan meneruskan melalui prosedur kehadiran darurat. HR meninjau secara independen, termasuk ketika batas pengiriman luring telah terlewati. Periode terkunci harus mengikuti prosedur revisi. Jika penugasan ambigu atau tidak tersedia, petugas perlu menghubungi supervisor.

**Akun & Hak Akses → Watermark & Bukti Foto** mengatur organisasi akun saat ini. HR dapat mencatat hasil penanganan permintaan penghapusan setelah proses verifikasi dan penghapusan terpisah. Pencatatan keputusan tidak menghapus berkas secara langsung.

## Pengoperasian

1. Jalankan migrasi Alembic 0088 dan 0089 sesuai prosedur deployment sebelum aplikasi baru digunakan. Deploy API dan dashboard sebelum klien mobile. Pastikan konfigurasi penyimpanan bukti dan fitur absensi sesuai organisasi.
2. Jadwalkan pekerjaan pembersihan yang sudah ada, `python -m app.jobs.run_cleanup`. Tinjau jadwal dan dampaknya sebelum mengaktifkan karena pekerjaan ini juga mencakup data lain. Batas organisasi untuk kategori operasional berlaku mulai waktu migrasi atau pembuatan organisasi. Pembersihan arsip lokal dijalankan saat aplikasi dibuka, arsip diakses dan pekerja latar berjalan.
3. Untuk pemulihan dan penandatanganan, ikuti [panduan perangkat](device-binding.md). Konfigurasi APK debug bawaan mengarah ke emulator Android. Gunakan konfigurasi build lingkungan tujuan untuk pengujian perangkat.
4. Uji pada perangkat pribadi dan kios dengan data sintetis. Periksa orientasi, izin GPS, biometrik, ruang penuh, kehilangan koneksi sebelum dan sesudah penerimaan server, pemulihan, penghapusan, pembatasan akses dan duplikasi. Periksa juga zona waktu lokasi yang berbeda dengan organisasi. Audit akses saat luring tersimpan lokal. Riwayat server hanya memuat laporan akses yang berhasil dikirim.
