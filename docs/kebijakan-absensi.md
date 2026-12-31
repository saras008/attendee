# Rancangan tab Kebijakan Absensi

Rancangan ini mengikuti [pewarisan aturan](adr/0014-pewarisan-kebijakan-absensi.md), [waktu absensi](adr/0015-waktu-absensi-dan-lembur.md), dan [siklus hidup versi](adr/0016-siklus-hidup-kebijakan-absensi.md).

## Halaman utama

Tampilkan judul Kebijakan Absensi, tindakan **Buat Kebijakan** untuk pengguna berwenang, lalu empat kartu yang memfilter daftar saat dipilih.

| Kartu | Isi |
| --- | --- |
| Aktif | Kebijakan yang berlaku saat ini |
| Terjadwal | Kebijakan yang akan berlaku |
| Menunggu Persetujuan | Perubahan yang memerlukan persetujuan kedua |
| Segera Berakhir | Kebijakan yang berakhir dalam 30 hari ke depan |

Kebijakan dasar berlaku tanpa batas sampai pengganti disahkan. Tampilkan peringatan khusus jika data lama masih memuat kebijakan dasar bertanggal akhir tanpa pengganti. Tampilkan status persetujuan terpisah dari status kebijakan. Kartu Menunggu Persetujuan memfilter pengajuan, sementara versi aktif tetap berlaku sampai penggantinya mulai berlaku. Pisahkan navigasi menjadi **Daftar Kebijakan**, **Simulasi**, dan **Riwayat Perubahan**.

Daftar menyediakan pencarian, filter cakupan, lokasi, dan status. Gunakan tabel pada desktop dan kartu pada layar kecil sesuai gaya halaman administrasi lainnya. Tampilkan nama dan kode, cakupan, verifikasi, masa berlaku, status, dan tindakan.

Sesuaikan menu dengan status dan kewenangan pengguna. Pilihan mencakup lihat detail, ubah draf, buat versi baru, duplikat kebijakan, bandingkan versi, simulasikan, ajukan persetujuan, setujui, tolak, arsipkan, dan hapus draf. Server memeriksa kewenangan dan lingkup organisasi untuk setiap tindakan.

## Formulir

Gunakan halaman tersendiri dengan indikator kelengkapan dan **Simpan Draf** di setiap tahap.

1. **Informasi Dasar** mencakup nama, kode, deskripsi, cakupan, dan masa berlaku.
2. **Lokasi & GPS** mencakup mode validasi, radius, akurasi, usia data GPS, dan deteksi lokasi palsu.
3. **Verifikasi Identitas** mencakup swafoto, pencocokan wajah, dan pemeriksaan keaktifan wajah.
4. **Waktu & Shift** mencakup waktu masuk dan pulang, toleransi, dan lembur.
5. **Luring & Persetujuan** mencakup kehadiran luring serta penanganan pengecualian.
6. **Tinjau & Terbitkan** merangkum aturan, konflik, dampak, dan kebutuhan persetujuan.

Untuk setiap aturan yang dapat diwarisi, sediakan pilihan **Ikuti kebijakan induk** atau **Atur khusus**. Selalu tampilkan nilai efektif dan sumbernya.

Sebelum penerbitan, wajibkan HR meninjau nilai lama dan baru, jumlah lokasi kerja, personel dan shift mendatang yang terdampak, konflik, serta kebutuhan persetujuan kedua.

## Simulasi

HR dan supervisor memilih personel, lokasi, tanggal, dan penugasan dalam lingkup kewenangannya. Tampilkan aturan efektif beserta sumbernya, batas waktu masuk dan pulang, persyaratan lokasi dan biometrik, serta kelayakan kehadiran luring. Pengguna dapat memasukkan waktu dan jarak untuk melihat contoh hasil validasi. Simulasi tidak membuat catatan kehadiran.

## Penugasan dan pengecualian

Untuk BKO lintas lokasi, gunakan lokasi tujuan dan jabatan personel. Penempatan utama tetap sama. Setiap penugasan memiliki kebijakan efektif, catatan masuk dan pulang, serta hasil validasi sendiri. Jumlahkan durasi kerja harian lintas penugasan. Gunakan ambang lokasi tempat kerja tambahan terjadi dan hitung setiap menit hanya sekali.

Personel tanpa jadwal dapat mengajukan kehadiran dengan alasan dan bukti. Validasi lokasi dan identitas tetap berlaku. Supervisor mengonfirmasi penugasan, lalu HR memberikan persetujuan akhir sebelum kehadiran masuk perhitungan resmi.

Jika kebijakan efektif tidak ditemukan, blokir pencatatan normal, jelaskan kendala kepada personel, dan arahkan ke pengajuan kehadiran darurat melalui supervisor. Kirim peringatan kritis ke HR dan catat gangguan dalam audit. Tunda penetapan alpa sampai kasus selesai.

Jika organisasi hanya memiliki satu HR Admin, pengajuan yang memerlukan persetujuan kedua dapat dieskalasikan kepada Super Admin platform yang berwenang. Pengaju dilarang menyetujui pengajuan sendiri. Kebijakan lama tetap berlaku selama menunggu persetujuan.

## Pemberitahuan

Gunakan notifikasi dalam aplikasi dan notifikasi push seluler. Kirim juga peringatan administratif penting melalui email jika tersedia.

| Peristiwa | Penerima |
| --- | --- |
| Penerbitan kebijakan baru | Personel dan supervisor terdampak |
| Perubahan aturan | Personel terdampak |
| Permintaan persetujuan | Administrator penyetuju |
| Persetujuan atau penolakan | Pengaju |
| Masa berlaku segera berakhir | HR Admin |
| Kebijakan darurat | Semua pihak terdampak |

## Kasus batas untuk pengujian

| Kasus | Hasil yang diharapkan |
| --- | --- |
| Shift berakhir saat izin luring masih berlaku dan bukti belum diterima | Tampilkan Menunggu Sinkronisasi. Setelah bukti masuk, tampilkan Perlu tinjauan. Tunda alpa sampai batas sinkronisasi terlewati dan peninjauan selesai. |
| Tambahan 45 menit di lokasi B dengan ambang 60 menit setelah bekerja di A dengan ambang 30 menit | Durasi aktual bertambah 45 menit sekali saja. Tambahan ini belum memenuhi ambang B. |
| [Kebijakan darurat](adr/0017-kebijakan-absensi-darurat.md) berlaku pukul 12.00–18.00 untuk shift 08.00–16.00 | Catatan masuk tetap utuh. Saat pulang, terapkan aturan darurat yang relevan dan catat kedua rujukan kebijakan dalam audit. |
| Pengganti kebijakan dasar menunggu persetujuan | Versi lama tetap aktif tanpa tanggal akhir. Pengajuan tampil di Menunggu Persetujuan. |
| Pengganti disahkan untuk mulai 1 Februari | Sistem menetapkan 31 Januari sebagai hari terakhir versi lama. Tidak ada jeda atau tumpang tindih. |

## Penggajian dan koreksi

Modul kehadiran menyediakan durasi kerja aktual, menit keterlambatan dan pulang awal, durasi lembur yang memenuhi syarat dan yang disetujui, serta status kehadiran dan ketidakhadiran. Modul penggajian menghitung nominal gaji, potongan, tarif lembur, dan tunjangan.

Setelah koreksi disetujui, hitung ulang status kehadiran, keterlambatan, durasi kerja aktual, kelayakan lembur, dan rekap terkait pada periode terbuka menggunakan kebijakan efektif penugasan asli. Jika koreksi memengaruhi lembur yang telah disetujui, wajibkan peninjauan ulang.

Perubahan kebijakan berlaku sejak tanggal efektifnya. Untuk menerapkan perubahan pada catatan historis, wajibkan pengajuan khusus dengan alasan, pratinjau dampak, dan persetujuan independen. Periode terkunci mengikuti mekanisme revisi resmi sesuai [ADR 0005](adr/0005-akses-dan-periode-laporan.md).

## Audit dan ekspor

Setiap perubahan kebijakan mencatat pelaku dan peran, waktu, nilai sebelum dan sesudah, alasan, versi, cakupan, dampak, serta pengaju, penyetuju dan hasil keputusan jika ada. Hanya pihak berwenang yang dapat membaca riwayat. Aplikasi tidak menyediakan pengubahan riwayat.

Sediakan PDF untuk dokumen kebijakan resmi, Excel untuk daftar kebijakan dan perbandingan versi, serta CSV untuk riwayat audit. Server memeriksa izin ekspor dan cakupan organisasi serta mencatat setiap ekspor dalam audit.

## Migrasi dan tahapan implementasi

Migrasikan kebijakan lama sebagai versi pertama dengan mempertahankan perilaku lama selama transisi. Jangan otomatis mengaktifkan persyaratan biometrik baru. Tandai konfigurasi yang memerlukan peninjauan HR dan sediakan pratinjau sebelum HR mengadopsi konfigurasi baru. Terapkan nilai bawaan baru pada kebijakan baru.

Setiap tahap memerlukan pengujian dan pemenuhan kriteria penerimaan sebelum fitur terkait diaktifkan.

| Tahap | Fokus | Contoh kriteria penerimaan |
| --- | --- | --- |
| 1 | Basis data, versi, pewarisan, migrasi | Versi pertama mempertahankan aturan lama. Setiap aturan warisan menunjukkan sumber yang benar. |
| 2 | Validasi dan penugasan | Dua shift pada hari yang sama dinilai terpisah. Shift lintas hari mempertahankan kebijakan awal. |
| 3 | Administrasi, formulir, simulasi | Simulasi menghasilkan aturan yang sama dengan validasi tanpa membuat catatan kehadiran. |
| 4 | Persetujuan, pemberitahuan, audit, ekspor | Server menolak persetujuan sendiri dan ekspor lintas organisasi. Perubahan serta ekspor yang sah tercatat. |
| 5 | Integrasi seluler, pengujian menyeluruh, peluncuran bertahap | Aturan yang dilihat personel sesuai penugasan. Pengajuan luring yang tersinkronisasi masuk peninjauan. |

## Implementasi tahap 1

Migrasi Alembic `0065_policy_versions` menambahkan tabel `attendance_policy_versions`. Setiap baris lama menjadi versi 1 dengan ID seri yang sama dengan ID kebijakan lama. Semua konfigurasi lama bertanda `legacy` dan `needs_review` agar HR dapat memeriksa tanggal akhir eksklusif, radius dari lokasi, dan persyaratan biometrik sebelum beralih. Tabel operasional dan bukti kehadiran lama tetap utuh. Jalankan migrasi sebelum menjalankan API baru dan hentikan penulisan dari API lama selama pergantian versi server. Downgrade menghapus riwayat dan draf di tabel baru.

API lama tetap mengatur absensi selama transisi. Pembuatan otomatis, pembuatan melalui API lama, dan perubahan melalui PATCH lama menyimpan salinan versi dalam transaksi yang sama. Kode kebijakan tetap. Perubahan melalui API lama memakai keterangan sistem sebagai alasan karena klien lama belum mengirim alasan. Selama transisi, kebijakan bawaan otomatis untuk organisasi baru masih mengikuti konfigurasi lama.

HR Admin dan Super Admin dapat memakai tiga rute di bawah `/api/v1/admin/attendance-policies` dalam lingkup organisasi yang diizinkan.

| Rute | Perilaku |
| --- | --- |
| `GET /versions?code=SEC` | Riwayat satu kode dari versi terbaru, termasuk aturan, status, dan penanda tinjauan. |
| `POST /drafts` | Simpan definisi baru dengan kode, nama, alasan, tanggal mulai, cakupan, dan aturan. Kode yang sama pada cakupan yang sama menghasilkan nomor versi berikutnya. |
| `POST /preview` | Pilih `office_id`, `on_date`, opsional `position_id` dan `draft_ids` untuk melihat nilai dan sumber setiap aturan. Maksimal satu draf per tingkat. |

Setiap draf memuat definisi lengkap untuk cakupannya. Pada tingkat organisasi, parameter yang tidak dikirim menggunakan nilai bawaan baru. Pada tingkat lokasi atau jabatan di lokasi, parameter yang tidak dikirim mengikuti induk. Nilai eksplisit seperti 0 dan false tetap berlaku. Draf organisasi tidak menerima tanggal akhir. Tanggal akhir draf lokasi dan jabatan bersifat inklusif.

Untuk meninjau dampak, bandingkan hasil pratinjau tanpa draf dengan hasil pada tanggal dan cakupan yang sama dengan ID draf terpilih. Pratinjau menunjukkan konfigurasi sebelum pemeriksaan layanan biometrik, perangkat, dan penugasan. Penyimpanan draf tidak menerbitkan kebijakan atau mengubah perilaku absensi. Integrasi mesin validasi, antarmuka HR, dan persetujuan mengikuti tahapan di atas.

## Implementasi tahap 2

Migrasi `0066_policy_runtime` menambahkan salinan kebijakan pada sesi absensi dan pilihan `inherit_grace` pada shift. Untuk mempertahankan arti data lama, shift dengan toleransi positif menggunakan nilai sendiri dan shift lama bernilai nol mewarisi kebijakan. Ketika membuat shift baru, pengiriman `grace_period_minutes` termasuk nilai nol menetapkan toleransi khusus kecuali `inherit_grace` diberikan secara eksplisit. Kirim `inherit_grace: true` untuk kembali mengikuti kebijakan. Downgrade menghapus kedua kolom ini.

### Pemilihan kebijakan

Server memilih versi baru dengan status `active` dan persetujuan `approved` yang mencakup tanggal bertugas. Dua versi baru yang disahkan dan tumpang tindih pada tingkat yang sama menghentikan proses. Pemilihan mengikuti lokasi penugasan dan jabatan personel di organisasi yang sama. Versi baru menggantikan konfigurasi lama di tingkat yang sama. Selama seluruh tingkat masih memakai kebijakan lama, perhitungan lama tetap berlaku.

Penerbitan melalui alur persetujuan merupakan bagian tahap 4. Draf tahap 1 tidak cukup untuk mengaktifkan aturan baru. Sebelum penerbitan, pastikan klien mendukung pengiriman bukti baru dan layanan biometrik atau penyimpanan swafoto yang diperlukan tersedia.

Pada pengiriman masuk, server memeriksa kembali versi dan penugasan terhadap sesi. Jika berubah, personel perlu membuat sesi baru. Catatan masuk menyimpan sumber aturan, toleransi, dan jadwal untuk digunakan kembali saat pulang, termasuk setelah tengah malam. BKO di luar penempatan tetap memerlukan penugasan dan BKO aktif yang cocok dengan organisasi, personel, lokasi, dan pos. Pencocokan roster tetap menggunakan batas awal dua jam yang digunakan modul roster.

### Kontrak bukti untuk versi baru

| Kondisi | Data dan perilaku |
| --- | --- |
| Sesi mengembalikan `requires_gps_capture` | Kirim `gps_captured_at` dengan zona waktu. Jika deteksi lokasi palsu aktif, kirim `is_mock_location`. Nilai positif atau sinyal yang hilang memerlukan pengambilan ulang. Sinyal berasal dari klien sehingga tidak membuktikan keaslian lokasi secara mandiri. |
| Sesi mengembalikan `requires_selfie` | Kirim gambar dalam `selfie_frame` berformat base64. Penyimpanan bukti harus aktif. |
| Pencocokan wajah wajib | Gunakan tantangan dan bukti biometrik yang ada. Layanan yang tidak tersedia menghalangi sesi. Tiga hasil verifikasi terakhir yang berturut-turut ditolak dalam lima menit menunda sesi biometrik baru sampai kurang dari tiga penolakan tersisa dalam jendela tersebut. |
| Di luar jendela normal atau masuk tanpa jadwal | Kirim `time_exception_reason`. Pengajuan masuk peninjauan. Alasan di luar radius tetap menggunakan `outside_geofence_reason`. |
| Sinkronisasi luring | Jendela pengiriman tunduk pada batas versi dan platform. Masa berlaku sesi dan peninjauan wajib tetap berlaku. |

Untuk shift tetap, keterlambatan dihitung penuh bila melewati toleransi. Waktu kerja setelah jadwal pulang dihitung terpisah dengan mengurangi istirahat pada rentang tersebut. Pada jadwal fleksibel, gunakan kelebihan durasi kerja aktual terhadap target. Jika ambang lembur tercapai, hitung durasi yang memenuhi syarat hingga batas kerja harian dengan memperhitungkan penugasan lain yang selesai pada tanggal bertugas yang sama. Hasil perhitungan masih memerlukan persetujuan untuk penggajian.

Pengujian integrasi menggunakan PostGIS terisolasi dan data sintetis dalam [test_policy_runtime.py](../tests/test_policy_runtime.py). Pengujian mengganti layanan penyimpanan eksternal dan model biometrik dengan pengganti lokal.

## Implementasi tahap 3

Jalankan migrasi `0067_policy_description` sebelum menggunakan portal baru. Deskripsi menjelaskan tujuan kebijakan, sedangkan alasan perubahan dicatat per versi.

Di tab **Kebijakan Absensi**, pilih kartu ringkasan untuk menyaring daftar, lalu buka detail untuk membandingkan versi. HR dan superadmin dapat membuat atau menyalin kebijakan di editor enam langkah. Setiap penyimpanan membuat versi draf baru. Menghapus draf yang belum diajukan hanya menghapus versi yang dipilih dan mencatat tindakan di audit. Seri yang memiliki lebih dari satu versi dan seluruh versinya masih draf belum berlaku dapat dihapus lewat **Hapus kebijakan** dengan alasan wajib; pemberitahuan draf tersebut ikut dibersihkan. Aturan aktif tetap berlaku selama penyusunan draf, dan versi yang pernah berlaku hanya dapat diarsipkan. Pengajuan, persetujuan dan publikasi masuk tahap 4.

Portal menggunakan rute di bawah `/api/v1/admin/attendance-policies` dalam organisasi sesi pengguna.

- `GET /catalog` menyediakan daftar versi, lokasi dan jabatan. Supervisor hanya dapat membaca kebijakan aktif dalam cakupannya.
- `POST /impact` membandingkan aturan efektif sebelum dan sesudah usulan serta menandai periode yang bertumpang tindih. Seorang karyawan dihitung sekali bila ada perubahan pada penempatan aktif di awal periode atau pada penugasan mendatang dalam periode tersebut. Jumlah shift hanya mencakup penugasan mendatang yang terdampak.
- `GET /assignments` dan `POST /simulate` menggunakan penugasan nyata. Supervisor hanya dapat menyimulasikan bawahan langsung di lokasi yang diizinkan. Hasil berdasarkan waktu dan jarak masukan, tanpa verifikasi perangkat atau biometrik dan tanpa membuat catatan absensi.
- `POST /drafts` menyimpan versi dan `DELETE /drafts/{draft_id}` menghapus satu draf. `DELETE /series/{series_id}?reason=...` menghapus seri yang seluruh versinya draf belum berlaku beserta pemberitahuannya; rujukan operasional, versi legacy, versi pernah berlaku, atau versi menunggu persetujuan ditolak dengan `409`. Server memeriksa izin pengelolaan organisasi untuk operasi tersebut dan mencatat penghapusan di audit.

## Implementasi tahap 4

Terapkan migrasi `0068_policy_workflow` sebelum menjalankan API baru. Setelah organisasi mempunyai versi nonlegacy, gunakan editor versi untuk perubahan berikutnya. Endpoint tulis lama mengembalikan konflik selama versi tersebut tersedia.

1. Pada langkah terakhir pilih **Simpan dan tinjau penerbitan**, atau pilih **Tinjau penerbitan** dari menu aksi draf. Server menghitung ulang aturan, konflik dan dampak versi tersimpan melalui `GET /versions/{version_id}/review`.
2. Periksa perubahan dan konfirmasikan penggantian jika ada satu versi sebelumnya yang bertumpang tindih. Jika tanggal mulai sama atau ada beberapa konflik, sesuaikan tanggal dalam draf baru. Tanggal mulai tidak boleh mendahului hari ini menurut zona waktu organisasi.
3. Pilih **Terbitkan kebijakan** untuk perubahan biasa atau **Ajukan persetujuan** untuk perubahan berisiko sesuai ADR 0016. Server memeriksa kembali hasil tinjauan di `POST /versions/{version_id}/decision`. Pengaju dapat membatalkan. HR atau Super Admin lain di organisasi sesi dapat menyetujui atau menolak. Jika dampak berubah selama menunggu, batalkan pengajuan dan ajukan versi baru.
4. Persetujuan, penutupan periode sebelumnya, audit dan antrean pemberitahuan tersimpan dalam satu transaksi. Versi terjadwal berlaku otomatis pada tanggal mulai. **Arsipkan** hanya berlaku untuk versi berakhir atau nonaktif. Pengarsipan mempertahankan periode historis.
5. Gunakan **Daftar Excel** atau **Audit CSV** di halaman utama. Detail versi yang disahkan menyediakan **Dokumen PDF**. Pilih versi pembanding dalam seri yang sama untuk **Perbandingan Excel**. Semua ekspor memerlukan izin kelola organisasi dan `reports.export` serta tercatat dalam audit.

### Pemberitahuan

`GET /notices` menampilkan 50 pemberitahuan terbaru milik pengguna dalam organisasi sesi. Proses latar belakang API memeriksa masa berlaku setiap jam dan membuat pengingat pada H-30, H-14, H-7 dan H-1. Kunci unik mencegah duplikasi pemberitahuan untuk penerima dan peristiwa yang sama.

Pengiriman eksternal diperiksa setiap menit. Email administratif menggunakan konfigurasi SMTP perangkat jika `DEVICE_NOTIFICATIONS_ENABLED` aktif. Untuk push, konfigurasikan `POLICY_PUSH_URL` berupa URL HTTPS relay dan `POLICY_PUSH_TOKEN` melalui pengelola rahasia. Relay menerima POST JSON berisi `organization_id`, `user_id`, dan `message` dengan bearer token dan header `Idempotency-Key`. Relay bertanggung jawab memetakan akun ke perangkat dan mencegah pengiriman ganda. Tanpa konfigurasi, pesan tetap di antrean. Pengujian memakai pengganti lokal untuk kedua jalur pengiriman. Integrasi aplikasi seluler masuk tahap 5.

## Implementasi tahap 5

Sebelum membuka kamera dan saat menerima absen masuk, server memeriksa apakah shift sebelumnya masih dalam batas pulang. Setelah batas tersebut lewat, karyawan dapat memulai hari kerja baru atau penugasan roster lain. Shift tetap memakai akhir jadwal ditambah toleransi pulang, sedangkan shift fleksibel memakai akhir jendela kerja. Jika catatan lama tidak menyimpan akhir jadwal, batasnya 24 jam sejak masuk ditambah toleransi pulang (bawaan 120 menit). Absen masuk ganda pada shift yang sama tetap ditolak. Jam pulang yang kosong tetap menunggu koreksi supervisor atau HR dan tidak diisi otomatis.

Kolom Verifikasi menghitung ulang penanda `missing_check_out` saat daftar catatan dimuat. Penanda ini hanya berlaku jika karyawan sudah masuk, batas pulang terlewati, dan jam pulang masih kosong. Penanda lama pada catatan yang sudah selesai tidak memengaruhi verifikasi. Keterlambatan dan pulang awal tetap dihitung terpisah.

Aplikasi Flutter membaca ringkasan `policy` dari sesi masuk atau pulang. Server memilih lokasi, tanggal bertugas, dan penugasan dari data karyawan. Ringkasan menampilkan jadwal dalam zona waktu lokasi, batas waktu, toleransi shift, radius, bukti identitas, dan izin luring. Saat pulang, aplikasi mengikuti jadwal yang disimpan ketika masuk meskipun shift melewati tengah malam. Sesi lama tanpa ringkasan tetap mengikuti konfigurasi fitur sebelumnya.

Swafoto dasar dikirim sebagai `selfie_frame`. Untuk verifikasi wajah, aplikasi menggunakan alur unggah biometrik. Saat lokasi wajib, waktu pengambilan GPS dan sinyal lokasi palsu berasal dari penyedia lokasi perangkat. Alasan waktu dan alasan lokasi disimpan terpisah agar keduanya dapat dikirim bersama pada percobaan ulang.

Jika pengiriman gagal sementara setelah sesi diperoleh dan kebijakan mengizinkan luring, aplikasi menyimpan pengajuan di antrean terenkripsi. Setelah server mengonfirmasi `pending_review`, status menjadi **Perlu tinjauan** dan aplikasi menghapus isi bukti dari item antrean. Pembuatan sesi tetap memerlukan koneksi. Batas sesi, batas kebijakan, dan batas platform tetap diperiksa server. Mekanisme ini belum menyediakan izin luring terpisah dan pemulihan bukti setelah pencabutan perangkat sebagaimana dirancang dalam ADR 0010.

### Peluncuran per organisasi

1. Terapkan migrasi sampai `0068_policy_workflow`. Tahap ini tidak mengubah skema. Sebelum memulai uji terbatas, tetapkan `POLICY_PUBLICATION_ORGS=[]` di semua instans API dan muat ulang konfigurasinya. HR tetap dapat menyusun draf dan melakukan simulasi.
2. Uji klien Android di lingkungan uji dengan perangkat terdaftar, penyimpanan bukti dan layanan biometrik yang sesuai. Periksa penugasan sementara, shift malam, toleransi nol, pengiriman ulang, penolakan lokasi palsu serta notifikasi. Gunakan akun sintetis.
3. Masukkan ID organisasi uji dalam daftar JSON `POLICY_PUBLICATION_ORGS`, lalu muat ulang semua instans. Hanya organisasi tersebut yang dapat mengajukan, menyetujui, atau menerbitkan versi baru. Periksa satu siklus masuk dan pulang serta antrean tinjauan sebelum menambah organisasi berikutnya. Tanpa variabel ini, penerbitan tersedia untuk semua organisasi sesuai hak akses masing-masing.
4. Jika bermasalah, hentikan penerbitan berikutnya dengan daftar kosong. Pembatasan ini tidak membatalkan versi yang sudah disahkan atau terjadwal. Untuk mengoreksi versi aktif, buka penerbitan bagi organisasi terkait dan terbitkan pengganti melalui alur persetujuan. Jangan menghapus riwayat atau mengubah snapshot absensi.

Uji otomatis utama berada di [runtime kebijakan](../tests/test_policy_runtime.py), [alur persetujuan](../tests/test_policy_workflow.py), serta pengujian Flutter di `mobile/test/features/attendance/`. Uji layanan eksternal memakai pengganti lokal. APK debug dipakai untuk pengujian internal saja.
