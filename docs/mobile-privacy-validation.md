# Privasi wajah dan validasi sebelum rilis

Produksi tetap menonaktifkan biometrik. Daftar persetujuan tertulis
`APPROVED_BIOMETRIC_RELEASES` kosong. Jangan mengaktifkan fitur berdasarkan
tes sintetis, pengaturan kalibrasi atau hasil satu perangkat. [Panduan produksi](PRODUCTION_HARDENING.md)
dan [prosedur pemulihan](mobile-receipts.md) berlaku bersama dokumen ini.

## Keputusan karyawan dan alternatif

1. Sebelum pengambilan wajah, jelaskan tujuan pendaftaran dan pencocokan
   untuk absensi, akses, masa simpan, penarikan dan jalur tanpa biometrik.
   Simpan keputusan karyawan, waktu dan versi pemberitahuan dalam berkas
   privat yang disetujui organisasi. Register hanya menyimpan kode berkas.
2. Petugas privasi yang berwenang menggunakan sesi web dan verifikasi ulang
   pada Register privasi. Pilih persetujuan biometrik wajah, masukkan kode
   berkas dan masa berlaku. Persetujuan umum tidak mencukupi. Akun karyawan
   harus terkait dengan subjek pada organisasi yang sama. Petugas tidak
   boleh mendaftarkan persetujuannya sendiri.
3. Untuk keputusan menolak sejak awal pilih penolakan biometrik wajah.
   Untuk izin aktif pilih cabut persetujuan. Penolakan dan penarikan
   menghentikan pemrosesan, menutup sesi dan mencabut template. Izin baru
   memerlukan pendaftaran baru. Penerimaan izin tidak menggantikan tinjauan
   HR atas template. Permintaan penghapusan umum tetap perlu ditangani dan
   dibuktikan oleh petugas, termasuk salinan di luar aplikasi.
4. Saat gagal, periksa cahaya merata, posisi wajah, izin kamera dan instruksi
   gerakan. Tiga hasil verifikasi ditolak berturut-turut dengan jarak
   masing-masing kurang dari 60 detik memicu jeda sampai 60 detik setelah
   hasil ketiga. Server memakai waktu penerimaan, termasuk untuk kirim ulang
   luring. Angka pada Retry-After adalah detik yang tersisa. Akun tetap dapat
   digunakan. Kegagalan transport dan hasil menunggu tinjauan tidak dihitung
   sebagai penolakan wajah.
5. Jika izin tidak diberikan, kamera tidak tersedia atau verifikasi berulang
   kali gagal, hubungi supervisor. Gunakan kebijakan absensi nonbiometrik
   yang berlaku atau pengajuan darurat melalui /attendance/emergencies.
   Pemeriksa harus memverifikasi identitas dengan cara alternatif, mencocokkan
   penugasan dan waktu, mencatat alasan serta bukti yang diperlukan lalu
   meminta tinjauan independen. Karyawan tidak dapat menyetujui dirinya
   sendiri. Untuk pemulihan bukti perangkat yang dicabut, ikuti jalur HR.
   Minta pembaruan wajah ke HR hanya bila karyawan memilih biometrik.
   Kebijakan nonbiometrik tertentu masih meminta selfie. Jika foto tidak
   dapat diambil, gunakan pengajuan dengan saksi.

## Inventaris dan penghapusan

| Data dan tujuan | Akses dan perlindungan | Masa simpan dan pemeriksaan |
| --- | --- | --- |
| Frame untuk kualitas, keaktifan dan pencocokan | Pipeline server, jangan salin frame atau embedding ke tiket, log atau dataset tanpa izin | Bedakan pemrosesan frame dari foto bukti, unggahan sementara dan antrean perangkat. Verifikasi penghapusan objek yatim secara terpisah. |
| Selfie bukti absensi | Akses sesuai peran dan lingkup, akses diaudit, penyimpanan objek eksternal di produksi | Foto absensi baru maksimal 61 hari atau lebih pendek sesuai kebijakan. Akses berhenti saat kedaluwarsa. Periksa objek asli, thumbnail, kegagalan dan referensi bersama. |
| Template dan skor | Template terenkripsi dan terikat organisasi, karyawan serta ID template. Pengelolaan oleh HR atau Super Admin sesuai kewenangan | BIOMETRIC_TEMPLATE_RETENTION_DAYS bawaan 90 hari. Template baru juga dibatasi masa izin. Penarikan menjadwalkan penghapusan saat pembersihan berikutnya. Skor upaya pendaftaran dan verifikasi dikosongkan sesuai umur upaya. Status keputusan tetap ada. |
| GPS untuk validasi lokasi | Akses sesuai peran dan penugasan | LOCATION_RETENTION_DAYS bawaan 90 hari untuk kolom koordinat dan akurasi pada rekaman, peristiwa dan artefak absensi. Periksa terpisah watermark, JSON lain, SOS, patroli dan data perjalanan. |
| Audit umum, absensi dan biometrik | Petugas berwenang sesuai lingkup. Register berisi referensi berkas, tanpa lampiran identitas | AUDIT_RETENTION_DAYS bawaan 90 hari. Pertahankan permintaan foto terbuka, kasus aktif dan catatan terkait penahanan sesuai hubungan yang tersedia. Masa simpan register dan audit cadangan eksternal perlu keputusan tersendiri. |

Jalankan `python -m app.jobs.run_cleanup` melalui worker terjadwal. Periksa
hasil per pekerjaan, termasuk `deleted`, `scores_cleared`, `failed` dan
`held` jika tersedia. Pantau backlog dan lakukan verifikasi ulang setelah
kegagalan. Pembersihan template berjalan juga saat biometrik dimatikan.

Penahanan pending dan held melindungi bukti dari penghapusan. Tanggal
tinjauan tidak otomatis melepaskan penahanan. Pemeriksa independen harus
mencatat keputusan. Penahanan tidak mengizinkan penggunaan ulang wajah.
Setelah dilepas, jalankan siklus pembersihan dan catat hasil agregat.
Pastikan kebijakan penyimpanan objek dan backup tidak menghapus bukti yang
ditahan atau memulihkan data yang sudah dihapus. Worker restore juga
membandingkan register, template, profil, upaya dan audit biometrik. Berikan
akses baca terbatas untuk tabel tambahan di replika sebelum latihan restore.

## Protokol evaluasi independen

- Pemilik risiko menetapkan batas FAR, FRR, APCER per jenis serangan dan
  BPCER, ukuran sampel, kriteria kelompok dan aturan penghentian sebelum
  evaluasi. Catat versi model, hash artefak, detektor, metode keaktifan,
  ambang, kamera, OS dan kondisi cahaya. Bekukan konfigurasi sebelum pengujian.
- Gunakan peserta berizin dengan pemisahan identitas antara kalibrasi dan
  evaluasi. Jangan gunakan foto produksi untuk tes. Laporkan distribusi skor,
  kegagalan mengambil gambar, kasus tinjauan, variasi perangkat dan kelompok
  yang disetujui. Jangan mengecualikan kegagalan secara diam-diam.
- FAR menghitung penerimaan salah dari percobaan identitas berbeda. FRR
  menghitung penolakan salah dari percobaan identitas sama. Catat cara
  menangani kasus tinjauan terlebih dahulu. Ukur keaktifan terpisah dari
  pencocokan. APCER menghitung presentasi serangan yang lolos, masing-masing
  untuk cetakan dan layar. BPCER menghitung presentasi asli yang ditolak.
  Uji juga rekaman ulang, tantangan salah, kedaluwarsa, wajah ganda,
  pencahayaan buruk, dan aksesibilitas. Pemeriksaan gerak dan tekstur saat
  ini belum mendapat sertifikasi PAD.
- Gunakan `python -m app.biometrics.evaluation` dengan JSON agregat melalui
  stdin per kelompok. Setiap pasangan berarti jumlah kesalahan lalu jumlah
  percobaan. Contoh aritmetika sintetis berikut tidak mewakili akurasi model.

```json
{"counts":{"far":[0,100],"frr":[2,100],"apcer_print":[1,100],"apcer_screen":[3,100],"bpcer":[2,100]}}
```

Bila ada batas tertulis, tambahkan objek `limits` dengan kelima kunci yang
sama dan nilai proporsi 0 sampai 1. Alat membandingkan batas atas interval
Wilson 95% dengan batas tersebut. Tanpa batas, alat hanya menampilkan angka.
Untuk 0 kesalahan dalam 100 percobaan, batas atas masih sekitar 3,70%.
Untuk pengulangan per peserta atau kelompok yang berkorelasi, gunakan analisis
terpisah yang mempertimbangkan pengelompokan. Alat ini tidak mengesahkan rilis.

Pemilik privasi, HR, keamanan, operasi dan penanggung jawab risiko mencatat
referensi keputusan serta laporan independen. Pertahankan fitur nonaktif
selama ada bukti yang belum lengkap atau ada perubahan model, ambang, metode
keaktifan maupun populasi yang memerlukan validasi ulang.

## Pemeriksaan agregat beberapa kelompok

Gunakan `python -m app.biometrics.evaluation --plan "$PLAN" < "$COUNTS"` untuk membandingkan setiap kelompok dengan rencana yang telah dikunci oleh pemilik risiko di luar repositori. Pisahkan kedua berkas. Gunakan hanya hitungan agregat. Pemetaan kode kelompok, bukti izin dan konfigurasi lengkap tetap di tempat dengan akses terbatas.

| Berkas | Kolom wajib |
|---|---|
| Rencana | `configuration` berupa SHA-256 heksadesimal huruf kecil dari konfigurasi evaluasi yang dibekukan. `groups` berupa daftar kode unik G diikuti tiga digit. `minimum_trials` dan `limits` masing-masing berupa objek dengan lima kunci metrik di atas, bernilai jumlah minimum positif dan batas proporsi yang disahkan. |
| Hitungan | `configuration` harus cocok dengan rencana. `groups` berupa objek dengan tepat semua kode yang direncanakan. Tiap nilai memuat `counts` seperti contoh sebelumnya, `unresolved_captures` dan `unresolved_reviews` berupa jumlah kasus yang belum diputuskan menurut protokol. |

Hasil `hold` (kode keluar 1) diberikan jika ada kasus terbuka, sampel kurang, atau batas atas Wilson melebihi batas risiko pada satu kelompok saja. Keluaran `review_only` (0) meminta peninjauan independen. Kode keluar 2 menunjukkan rencana atau masukan yang tidak dapat diperiksa. Alat tidak dapat memverifikasi asal hash, membuktikan semua data tercatat atau mengesahkan ambang, izin dan rilis. Periksa kelengkapan terhadap catatan pelaksanaan secara terpisah. Lihat [uji sintetis](../tests/test_face_plan.py) untuk contoh struktur tanpa data peserta.
