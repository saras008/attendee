# Panduan Danru — Menyiapkan Rute Patroli dan QR Checkpoint

Buka dashboard web, lalu pilih **Patroli → Rute** dan lokasi tugas. Gunakan akun Danru yang memiliki akses pengelolaan di lokasi tersebut. Jika tab **Daftar Checkpoint** atau **Shift Ini** tidak muncul, minta HR/Admin memeriksa peran dan cakupan lokasi akun Anda.

Ilustrasi di bawah mengikuti nama tombol versi dashboard terbaru. Nama lokasi dan kode yang ditampilkan adalah contoh.

![Empat tahap menyiapkan patroli](screenshots/panduan-rute/alur.svg)

| Istilah | Contoh |
| --- | --- |
| **Checkpoint** | Titik pemeriksaan fisik, misalnya Gerbang Utama. |
| **Rute** | Urutan checkpoint yang dikunjungi, misalnya Gerbang Utama → Parkir → Pos Belakang. |
| **Putaran** | Satu pelaksanaan rute pada jam tertentu, misalnya Rute Keliling Gedung A pukul 09.00–09.30 oleh petugas yang dipilih. |

## 1. Buat checkpoint

![Cara mengisi formulir checkpoint](screenshots/panduan-rute/checkpoint.svg)

1. Buka **Daftar Checkpoint → Tambah Checkpoint**. Pilih **Lokasi patroli**, lalu isi nama dan kode yang mudah dicocokkan di lapangan, misalnya **Gerbang Utama** dan **GATE-01**. Buat satu checkpoint untuk setiap titik pemeriksaan.
2. Klik peta di posisi petugas akan memindai label. Kolom **Latitude** dan **Longitude** mengikuti titik yang dipilih. Jika sudah memiliki koordinat yang akurat, masukkan langsung ke dua kolom tersebut.
3. Isi **Jarak maksimum pemindaian (meter)**. Form menerima **10–500 meter** dan nilai awalnya **50 meter**. Nilai ini mengatur seberapa jauh petugas boleh berada dari pin saat memindai. Pilih jarak sesuai kondisi lokasi, lalu uji dari posisi petugas berdiri.
4. Klik **Buat Token QR Otomatis → Simpan Checkpoint**. Token adalah nilai yang dibaca aplikasi dari QR, sedangkan kode seperti **GATE-01** membantu tim mengenali label.

## 2. Cetak dan pasang QR

![Cara mencetak, memasang, dan menguji label QR](screenshots/panduan-rute/qr.svg)

1. Setelah menyimpan checkpoint baru, periksa nama dan kode pada pratinjau. Klik **Cetak label**.
2. Pasang label di titik fisik yang sesuai dengan pin. Pastikan label mudah dijangkau, terbaca, dan terlindung dari cuaca atau kerusakan. Ulangi untuk setiap titik.
3. Jika label rusak, buka **Daftar Checkpoint → Cetak QR** pada baris titik terkait. Masukkan **token QR yang sedang berlaku**, klik **Verifikasi dan pratinjau**, lalu **Cetak label**. Jika token tidak tersedia, koordinasikan penggantian dengan pengelola checkpoint. Setelah token diganti dan disimpan, pasang label baru dan tarik label lama.
4. Uji lewat aplikasi petugas setelah putaran ditugaskan. QR yang terbaca kamera masih harus memenuhi pemeriksaan lokasi dan penugasan di aplikasi.

## 3. Buat dan aktifkan rute

![Cara mengaktifkan rute dan menjadwalkan putaran](screenshots/panduan-rute/rute.svg)

1. Klik **Buat Rute**, pilih lokasi yang sama dengan checkpoint, isi kode dan nama yang mudah dikenali, lalu klik **Simpan Draf Rute**.
2. Di **Daftar Rute**, klik **Atur Urutan Checkpoint**. Tambahkan checkpoint aktif dari lokasi rute. Gunakan tombol panah atau tarik baris untuk mengatur urutan kunjungan.
3. Klik **Simpan Urutan** jika masih menyusun draf. Jika sudah siap, klik **Tinjau Sebelum Aktivasi → Aktifkan rute**.
4. Periksa bahwa status rute menjadi **Siap ditugaskan**. Satu rute aktif bisa digunakan kembali untuk beberapa putaran pada shift yang sama.

## 4. Jadwalkan dan uji putaran pertama

1. Klik **Jadwalkan Putaran** dari **Daftar Rute**, atau buka **Shift Ini** dan klik **Jadwalkan Putaran Patroli**.
2. Pilih lokasi, tanggal tugas, serta shift sekuriti yang sudah diterbitkan. Pilih rute dan petugas, isi **Waktu mulai tugas** dan **Waktu selesai tugas**, lalu klik **Simpan**. Jam mengikuti zona waktu lokasi.
3. Periksa bahwa nama petugas muncul di putaran pada **Shift Ini**. Jika Anda menyimpan putaran dengan pilihan **Belum ditugaskan**, isi petugas sebelum pelaksanaan.
4. Pada waktu putaran, minta petugas membuka tugas patroli di aplikasi, mendatangi titik, dan memindai label. Cocokkan nama checkpoint dan periksa bahwa progres putaran bertambah di dashboard.

## Jika ada kendala

| Kendala | Yang diperiksa |
| --- | --- |
| Checkpoint tidak muncul saat menyusun rute | Cocokkan lokasi checkpoint dengan lokasi rute dan periksa status aktifnya. |
| Tombol aktivasi rute belum bisa dipakai | Pastikan rute memiliki setidaknya satu checkpoint dan seluruh checkpoint dalam daftar masih aktif. |
| Shift atau petugas tidak muncul | Periksa lokasi, tanggal, dan jadwal sekuriti yang sudah diterbitkan. Jika simpan gagal, baca pesan validasi untuk memeriksa cuti atau tugas yang bentrok. |
| QR terbaca tetapi pemindaian ditolak | Cocokkan label dengan checkpoint pada putaran, pastikan petugas yang memindai memang ditugaskan, cek waktu tugas, dan pastikan GPS berada dalam jarak pemindaian. |
| Checkpoint tidak bisa diubah | Periksa apakah titik masih digunakan putaran terjadwal atau berlangsung. Tinjau putaran terkait sebelum mengubah QR, lokasi, atau status. |

## Menyiapkan putaran satu minggu sekaligus

1. Di **Patroli → Rute → Shift Ini**, pilih lokasi, tanggal dengan jadwal sekuriti yang sudah terbit, dan shift yang ingin diatur. Klik **Rencana Patroli Mingguan**.
2. Tambahkan satu **Aturan Putaran** untuk setiap putaran. Pilih rute aktif, isi menit sejak shift mulai dan durasi, lalu **Simpan Pola**. Untuk shift yang mulai pukul 22.00, isi 180 menit untuk putaran pukul 01.00. Ulangi untuk setiap jenis shift yang memakai pola patroli.
3. Pilih Senin awal minggu, lalu klik **Pratinjau Minggu**. Pratinjau memakai seluruh pola di lokasi tersebut dan jadwal sekuriti yang sudah terbit. Tinjau jam, petugas usulan, dan putaran **Butuh petugas**. Ubah pilihan petugas atau hilangkan centang jika putaran belum perlu disimpan.
4. Klik **Simpan Putaran Terpilih**. Periksa ringkasan hasil. Putaran yang sudah ada tetap dipertahankan. Untuk putaran yang disimpan dengan status **Butuh petugas**, isi petugas dari **Shift Ini** sebelum patroli dimulai.

## Tinjau perubahan roster dan ganti petugas

- Setelah jadwal shift diterbitkan, buka **Rencana Patroli Mingguan** untuk meninjau draf dari pola lokasi dan roster terbit. Jika roster berubah saat pratinjau masih terbuka, muat ulang sebelum menyimpan.
- Di **Shift Ini → Perlu Tindakan**, periksa **Butuh petugas**, **Roster berubah**, atau **Bentrok jaga pos**. Putaran yang sudah disimpan tetap terlihat untuk ditinjau.
- Di aplikasi Danru, buka **Status Tim → Kelola petugas putaran**. Pilih putaran, pilih petugas pengganti yang tersedia, isi alasan, lalu pilih **Simpan Petugas**. Progres checkpoint tetap tersimpan dan pemindaian yang sudah dilakukan tetap tercatat atas nama pemindai awal.

## Pemerataan patroli dan revisi pola

- Pratinjau mengutamakan petugas dengan putaran tersimpan dan usulan lebih sedikit pada lokasi dan minggu yang sama. Jika target minimum jaga pos dikonfigurasi untuk shift tersebut, usulan patroli mempertimbangkan kecukupan petugas di pos sepanjang putaran. Putaran yang belum menemukan petugas bisa disimpan sebagai **Butuh petugas**.
- Untuk mengubah pola, isi **Berlaku mulai tanggal** dan pilih **Simpan Revisi Pola**. Pratinjau memakai aturan yang berlaku pada setiap tanggal tugas. Putaran tersimpan tetap mengikuti jadwalnya. Buka **Riwayat Revisi** untuk melihat tanggal berlaku dan jumlah aturan tiap revisi.
- Buka **Ringkasan Putaran Tersimpan** untuk melihat jumlah putaran terisi, kosong, mengalami pergantian petugas, dan terlewat per shift. Putaran dianggap terlewat jika waktu selesai sudah berlalu tanpa checkpoint yang dipindai.


## Checkpoint indoor dengan QR utama

1. Di **Daftar Checkpoint**, pilih **QR utama (indoor)** dan tulis lantai atau penanda fisik. Koordinat opsional. Jika koordinat diisi, radius menjadi acuan untuk menandai GPS yang berada di luar titik.
2. Cetak label QR, pasang di titik fisik, tambahkan checkpoint ke rute, dan tugaskan satu putaran uji. Di aplikasi petugas, hasil **Terverifikasi melalui QR** dapat tercatat ketika GPS lemah atau tidak tersedia.
3. Jika GPS yang akurat berada di luar radius, buka **Monitoring → Riwayat Scan → Tinjau scan** untuk menyetujui atau menolak dengan alasan. Scan belum menambah progres selama menunggu tinjauan. Selesaikan tinjauan sebelum finalisasi putaran.

## Daftarkan checkpoint lapangan dari HP

1. Danru atau Korlap membuka **Status Tim → Daftarkan checkpoint**. Pilih lokasi dalam cakupan, isi nama dan kode, lalu pilih **QR utama (indoor)** atau **QR + GPS**. Ambil foto titik dari kamera. Untuk **QR + GPS**, ambil posisi dari lokasi pemasangan.
2. Klik **Kirim draf**. Pengelola lain membuka **Patroli → Rute → Daftar Checkpoint → Draf lapangan → Tinjau draf**, memeriksa foto dan penanda fisik, lalu mencatat alasan persetujuan.
3. Klik **Setujui dan aktifkan**, lalu cetak label dari dialog persetujuan. Simpan label atau token di tempat yang dikendalikan pengelola untuk kebutuhan cetak ulang.
4. Pada checkpoint kritis, gunakan **Wajibkan foto label dan area saat scan**. Petugas memotret label dan area sekitarnya dari kamera aplikasi. Gunakan **Riwayat** untuk menelusuri perubahan pengaturan, pergantian QR, dan keputusan tinjauan scan.
