# Kapasitas bertingkat dan isolasi inferensi

31 Desember 2026 · Codex · basis 0bab090 dengan perubahan lokal. [Tiket 38](issues/38-skala.md), [baseline 24](verification-24.md) dan [latihan rilis 27](verification-27.md). Belum ada persetujuan perluasan.

## Pengulangan terisolasi

Gunakan host khusus dengan Docker lokal, citra PostGIS 16-3.5 dan lingkungan Python proyek. Setiap tingkat mendapat database sementara baru dengan pemeriksaan marker. Tidak ada URL tujuan, data nyata atau kredensial produksi. Jalankan dari akar proyek.

```sh
.venv/bin/python -m unittest tests.test_scale_workers tests.test_scale_mobile
.venv/bin/python scripts/scale_mobile.py
```

[Peluncur](../../scripts/scale_mobile.py) menjalankan baseline 50/50, dilanjutkan 1.000/300, 5.000/1.500 dan 10.000/3.000. Keluaran bukan nol menghentikan rangkaian. Untuk diagnosis tingkat pertama sesudah baseline, gunakan `scripts/test-isolated.sh --scale-capacity 1000`. Jangan menguji tingkat berikutnya jika target sebelumnya gagal. Jangan menggunakan scripts/load_test.py terhadap layanan nyata untuk latihan ini.

[Fixture](../../tests/test_pilot_capacity.py) membuat akun pengguna, pegawai dan penempatan. Hanya kelompok pengirim yang melakukan pendaftaran wajah sintetis, login perangkat dan pembuatan sesi. Persiapan terpisah dari pengukuran. Masa berlaku sesi uji diperpanjang seperti pada tiket 24. Peluncur skala menetapkan masa token akses 1.440 menit hanya untuk proses sintetis agar persiapan berurutan tidak menghabiskan jendela sinkronisasi. Konfigurasi layanan asli tetap sama.

Lepaskan seluruh antrean bersamaan dengan delapan pengirim aktif. Setiap peristiwa memuat GPS, bingkai sintetis dan transaksi bertanda tangan. Kirim ulang dengan ID batch baru. Cocokkan ID peristiwa, kehadiran, organisasi, pegawai, verifikasi, GPS dan hash berkas. Respons pending_review hanya menyatakan penerimaan teknis. P95 dihitung pada peringkat atas 95% waktu dari pelepasan hingga penerimaan pertama. Waktu pengosongan mencakup pengiriman ulang. Hentikan kenaikan saat ada penolakan, bukti hilang, duplikasi, P95 di atas 60 detik atau antrean melebihi 600 detik.

## Isolasi dan batas

BIOMETRIC_ISOLATED_THREADS=false secara bawaan. Simulasi skala mengaktifkan pool khusus per proses menggunakan batas BIOMETRIC_INFERENCE_CONCURRENCY yang sudah ada. Validasi tetap ditunggu, pengecualian diteruskan dan konteks permintaan dipertahankan. Empat tes lulus untuk urutan tingkat, penghentian sesudah gagal, propagasi kesalahan dan ketersediaan executor umum selama inferensi tertahan. Untuk kembali ke pengaturan standar matikan opsi dan mulai ulang proses sesuai prosedur operasi. Tidak ada perubahan konfigurasi layanan aktif.

Waktu CPU dan RSS puncak mengukur proses pengujian FastAPI termasuk klien dalam proses. RSS juga mencakup persiapan. Tidak mencakup memori kontainer PostGIS, jaringan Android, Redis, layanan penyimpanan nyata atau ONNX. Ulangi pada infrastruktur setara pilot dan ukur saturasi per proses sebelum memisahkan notifikasi, rekap, laporan dan pembersihan. Jangan mengubah ambang produksi berdasarkan simulasi ini.

## Hasil dan keputusan

**Tahan peningkatan beban.** P95 125,0932 detik melampaui batas 60 detik. Lihat [ringkasan pengukuran](verification-38.json). Perintah mengembalikan kode 1 pada pemeriksaan P95 setelah rekonsiliasi berhasil, dengan 10 peringatan. Waktu pengosongan 131,507 detik memenuhi batas 600 detik. Dua ambang ini memiliki tujuan berbeda dan keduanya wajib terpenuhi.

| Akun / kiriman | Rasio diterima | P95 sejak pulih | Pengosongan | Keputusan |
|---|---|---|---|---|
| 50 / 50 | 100% | 26,12 dtk | Terakhir diterima 29,32 dtk | Baseline historis 24. Waktu pengosongan termasuk retry belum diukur di baseline |
| 1.000 / 300 | 100% | 125,09 dtk | 131,51 dtk termasuk retry | Gagal P95 |
| 5.000 / 1.500 | Belum diuji | — | — | Tertahan |
| 10.000 / 3.000 | Belum diuji | — | — | Tertahan |

Percobaan awal memakai masa token 15 menit. Saat beberapa kontainer lain berjalan, persiapan lebih dari 17 menit dan permintaan awal mendapat HTTP 401. Hasil tersebut tidak digabung. Simulasi kedua berjalan pada database baru dengan masa token khusus fixture. Persiapan 182,53 detik berada di luar pengukuran. Karena beban host berbeda, waktu persiapan kedua percobaan tidak dapat dibandingkan sebagai hasil optimasi.

- 300 kiriman pertama diterima untuk tinjauan, 300 pengulangan mengembalikan ID yang sama. Terdapat 300 catatan, 300 peristiwa dan 300 foto dengan hash sesuai. Tidak ada transaksi yang terlewat.
- P95 tunggu pengirim 123,2647 detik. P95 permintaan pertama 3,2941 detik. P95 inferensi 4,9 milidetik dari 600 pekerjaan sintetis, puncak tiga pekerjaan aktif atau menunggu dengan batas empat. Jangan menjumlahkan P95 ini.
- Waktu CPU gabungan proses 35,106 detik selama sinkronisasi, RSS puncak proses 306,55 MiB. Ini tidak mengukur konsumsi RAM ponsel.
- Delapan pengirim menahan slot sampai respons pengiriman ulang diterima. Hasil menunjukkan antrean pengirim mendominasi skenario lonjakan, tanpa membuktikan saturasi server atau manfaat kausal isolasi thread. Pertahankan batas produksi. Bandingkan jalur kiriman awal dan jalur retry terpisah pada host khusus, dengan konkurensi terukur dan skenario asli sebagai kontrol. Ulangi 1.000/300 sebelum menaikkan tingkat.

## Gelombang keenam · pengiriman pertama diprioritaskan

Pada 31 Desember 2026 jalankan `bash scripts/test-isolated.sh --scale-capacity 1000 --first-pass` untuk mengulang [pembanding lokal](verification-38-first-pass.json). Delapan pengirim menghabiskan antrean percobaan pertama sebelum memeriksa pengiriman ulang. Urutan sinkronisasi Android dan pengujian standar tetap sama.

| Ukuran | [Standar sebelumnya](verification-38.json) | Pembanding |
|---|---:|---:|
| P95 antrean | 123,26 dtk | 76,70 dtk |
| P95 API | 3,29 dtk | 3,26 dtk |
| P95 sinkronisasi | 125,09 dtk | 78,43 dtk |
| Durasi termasuk pengulangan | 131,51 dtk | 129,92 dtk |
| Diterima unik / diuji ulang | 300 / 300 | 300 / 300 |

Uji gagal pada ambang P95 60 detik meski seluruh transaksi selesai dalam 600 detik. Tidak ada duplikasi. Waktu menunggu di pengirim mendominasi. Dua pengukuran terpisah ini belum membuktikan peningkatan produksi. Inferensi sintetis dan API lokal belum mewakili ONNX, Redis dan jaringan lapangan. Tetap tahan tingkat 5.000 dan 10.000 akun. Uji berikutnya perlu mengukur kejenuhan pengirim dan server secara terpisah di host khusus dengan profil kedatangan lapangan.

## Gelombang ketujuh · respons sinkronisasi

1 Januari 2027 WIB. [Endpoint](../../app/attendance/api.py) membentuk respons dari hasil yang sudah diperiksa [layanan](../../app/attendance/services/sync_service.py). Jalur normal tidak membuka transaksi baca kedua setelah commit. Kueri batch yang sudah ada memeriksa organisasi, pekerja dan ID batch. Rekonstruksi riwayat lama dan pemeriksaan standby tetap berlaku. Tidak ada perubahan skema atau konfigurasi. Untuk pemulihan, kembalikan kedua fungsi ke jalur pembacaan setelah commit.

Uji PostGIS sementara berikut lulus 35 kasus dengan 64 peringatan dalam 427,62 detik, termasuk tiga tes unit snapshot yang juga dihitung di regresi Python. Uji integrasi mencocokkan POST awal, POST ulang dan GET, menolak perubahan isi pada ID yang sama dan memeriksa metadata internal tidak dikirim.

```sh
bash scripts/test-isolated.sh tests/test_attendance_api.py tests/test_attendance_continuity.py tests/test_receipt_durability.py tests/test_sync_snapshot.py --show-capture=no
bash scripts/test-isolated.sh --scale-capacity 1000
```

Dua percobaan awal terputus sebelum pytest ketika berkas skrip berubah. Pengulangan menggunakan isi skrip yang dibaca utuh saat memulai. Host menjalankan beberapa pekerjaan Docker secara bersamaan. Hasil tidak mengisolasi efek perubahan kode.

[Hasil standar terbaru](verification-38-wave7.json) · Delapan slot pengirim, 1.000 akun, 300 transaksi pertama dan 300 pengulangan langsung. Sebanyak 300 ID unik diterima tanpa duplikasi. Pengosongan 133,12 detik memenuhi batas 600 detik. P95 sinkronisasi 127,39 detik gagal memenuhi batas 60 detik. P95 antrean pengirim 123,74 detik, API 3,45 detik dan inferensi sintetis 3,8 milidetik. Persentil tiap kelompok tidak dapat dijumlahkan. Waktu CPU proses 29,88 detik dan RSS puncak 250,55 MiB.

Dibanding standar lama 125,09 detik, belum ada bukti percepatan ujung ke ujung. Pembanding 78,43 detik menggunakan urutan berbeda. Pertahankan status tertahan, tanpa uji tingkat berikutnya. Langkah berikutnya adalah validasi dari pengirim terpisah pada host khusus dengan kumpulan koneksi sesuai staging, sambil mempertahankan profil standar dan batas 60 detik.

## Gelombang kedelapan · 1 Januari 2027 WIB

[Sinkronisasi](../../app/attendance/services/sync_service.py) menggunakan satu pencarian untuk ID klien dan kunci idempotensi dalam lingkup organisasi serta karyawan, dengan prioritas ID klien. Pembacaan organisasi ditunda hingga evaluasi kebijakan memerlukannya. [Pemeriksaan karyawan](../../app/biometrics/services/_common.py) menyegarkan objek saat mengambil kunci baris sebelum memeriksa status aktif. Kontrak, skema dan batas koneksi produksi tetap. Untuk pemulihan, kembalikan perubahan kedua fungsi dan ulangi uji sinkronisasi.

Pada PostGIS sementara, 36 tes terarah lulus termasuk [isolasi ID dan perubahan status karyawan](../../tests/test_sync_lookup.py), dengan dua peringatan deprekasi. Profil pool memakai pengaturan klaster bawaan lewat api_limits pada satu event loop API lokal. Selama lonjakan terjadi 600 peminjaman, empat koneksi baru setelah pemanasan, delapan dipakai bersamaan pada puncak dan 21.300 eksekusi SQL. Tidak ada koneksi dipinjam setelah pengujian.

| Profil | P95 antrean | P95 API | P95 sinkronisasi | Durasi termasuk retry | CPU proses | RSS puncak |
|---|---:|---:|---:|---:|---:|---:|
| [Standar NullPool](verification-38-wave8-standard.json) | 70,70 dtk | 2,23 dtk | 72,27 dtk | 74,83 dtk | 23,53 dtk | 295,55 MiB |
| [Pool klaster 8+0](verification-38-wave8-pool.json) | 26,74 dtk | 1,11 dtk | 27,31 dtk | 28,48 dtk | 18,99 dtk | 313,34 MiB |

Kedua profil memakai delapan pengirim dengan retry langsung, 1.000 akun, 300 transaksi unik diterima (100%) dan 300 retry, tanpa duplikasi. Pengukuran berurutan pada host bersama memakai inferensi sintetis. Profil pool dijalankan sebelum ekstraksi fungsi pencarian ke _prior_event, dengan ekspresi SQL sama. Pengujian ini belum memisahkan pengaruh host dan pool. Profil standar melampaui batas P95 60 detik. Tahan tingkat 5.000 dan 10.000 serta distribusi. Ulangi pada host khusus dengan konfigurasi, jaringan dan inferensi setara staging.

```sh
bash scripts/test-isolated.sh tests/test_sync_lookup.py tests/test_sync_snapshot.py tests/test_attendance_api.py tests/test_attendance_continuity.py tests/test_receipt_durability.py --show-capture=no
bash scripts/test-isolated.sh --scale-capacity 1000 --cluster-pool
bash scripts/test-isolated.sh --scale-capacity 1000
```

## Gelombang kesembilan · 1 Januari 2027 WIB

[Mesin absensi](../../app/attendance/services/attendance_engine.py) dan [sinkronisasi](../../app/attendance/services/sync_service.py) memakai [pencarian terikat pekerja dan organisasi](../../app/attendance/repositories.py) dengan prioritas historis masing-masing. ID klien tetap didahulukan saat sinkronisasi. Mesin masuk dan pulang mendahulukan kunci idempotensi. Kunci baris karyawan tetap diambil sebelum pemeriksaan transaksi. Batch disimpan satu kali setelah hasil setiap item ditentukan dan sebelum commit. Tidak ada perubahan skema, otorisasi, durabilitas maupun konfigurasi produksi.

Profil klaster kini memakai engine dan dependensi sesi API. Uji membandingkan batas pool dengan standar Compose 8 koneksi, tanpa overflow dan timeout 30 detik. Satu proses TestClient mengakses PostGIS sementara, tanpa penyeimbang beban atau inferensi nyata. Hasil standar menggunakan NullPool. Perintah kapasitas sama seperti gelombang 8.

| Profil | P95 antrean | P95 API | P95 sinkronisasi | Durasi termasuk retry | CPU proses | RSS puncak |
|---|---:|---:|---:|---:|---:|---:|
| [Pool API](verification-38-wave9-pool.json) | 24,16 dtk | 0,74 dtk | 24,52 dtk | 25,53 dtk | 20,36 dtk | 265,19 MiB |
| [Standar](verification-38-wave9-standard.json) | 84,44 dtk | 3,06 dtk | 85,94 dtk | 90,02 dtk | 26,70 dtk | 296,16 MiB |

Kedua profil 1.000 akun menerima 300/300 transaksi unik dan memeriksa 300 pengulangan langsung. Puncak pool delapan koneksi. Jumlah eksekusi SQL saat lonjakan 20.400, sebelumnya 21.300. Beban host bersama berubah di antara pengukuran. P95 standar melebihi target 60 detik dan hasil standar gelombang 8 sebesar 72,27 detik. Tahan tingkat 5.000 dan 10.000. Ulangi berurutan pada host khusus. Untuk pemulihan, kembalikan perubahan repositori, mesin absensi dan sinkronisasi bersama lalu jalankan ulang regresi.

49 tes lulus dengan dua peringatan deprekasi.

```sh
bash scripts/test-isolated.sh tests/test_sync_lookup.py tests/test_attendance_units.py tests/test_sync_snapshot.py tests/test_attendance_api.py tests/test_attendance_continuity.py tests/test_receipt_durability.py --show-capture=no
```

## Gelombang kesepuluh · 1 Januari 2027 WIB

[Otorisasi luring](../../app/attendance/services/offline_grants.py) mengembalikan sesi yang cocok dengan grant untuk pengiriman baru bertanda tangan. [Sinkronisasi](../../app/attendance/services/sync_service.py) menggunakannya kembali. Pemeriksaan token, tanda tangan dan konsumsi atomik tetap berlaku. Pengiriman lama tanpa grant masih membaca sesi. Regresi terarah 49/49 lulus. Untuk pemulihan, kembalikan kontrak internal bersama kedua pemanggil sync_service dan emergency. Tidak ada migrasi.

[Pembanding](../../scripts/compare_sync.py) membuat salinan sumber per pasangan, menunggu tiga pemeriksaan tanpa PostGIS sementara lain lalu menjalankan setiap profil di database terpisah. Pemantauan lima detik memeriksa kontainer otomatis terhapus dari citra PostGIS 16-3.5 dengan tmpfs. Tidak ada tumpang tindih atau kesalahan pemantauan yang terdeteksi. Citra lain, aktivitas lebih singkat dari interval, layanan menetap dan beban host tetap mungkin memengaruhi hasil. Dua putaran memiliki hash berbeda karena perubahan alat dan kode lain selama gelombang ini. Bandingkan profil di dalam setiap putaran. Mode pertama dimulai dari salinan sebelum koreksi mode monitor web. Mode kedua memakai salinan sesudah koreksi.

| Urutan | Koneksi baru | P95 antrean | P95 API | P95 sinkronisasi | Durasi termasuk retry |
|---|---:|---:|---:|---:|---:|
| [A1 pool API](verification-38-wave10-compare.json) | 4 | 16,48 dtk | 0,39 dtk | 16,79 dtk | 17,77 dtk |
| A2 standar NullPool | 600 | 75,20 dtk | 2,03 dtk | 77,38 dtk | 81,21 dtk |
| [B1 standar NullPool](verification-38-wave10-reverse.json) | 600 | 75,06 dtk | 1,98 dtk | 76,16 dtk | 80,37 dtk |
| B2 pool API | 4 | 17,78 dtk | 0,75 dtk | 18,25 dtk | 19,10 dtk |

Setiap pengujian menggunakan 1.000 akun, delapan pengirim, 300 transaksi unik diterima (100%), 300 pengulangan langsung dan 20.100 eksekusi SQL. Gelombang 9 mencatat 20.400 eksekusi pada pool. Koneksi baru hanya dihitung saat lonjakan sesudah persiapan. Pada tiap pengujian, puncak peminjaman delapan koneksi. Pool API memenuhi target lokal, sedangkan standar melewati 60 detik dalam kedua urutan. Tahan kenaikan tingkat. Alat mengembalikan 1 untuk kedua pasangan. Jalankan ulang dari akar proyek.

```sh
.venv/bin/python -m scripts.compare_sync
.venv/bin/python -m scripts.compare_sync --standard-first
```

TestClient satu proses dan inferensi sintetis belum membuktikan kapasitas klaster produksi. Pertahankan batas pool dan lakukan pengukuran berikutnya pada host khusus, dengan klien eksternal, beberapa proses API, Redis serta inferensi aktual.

Gelombang 11 · [Bukti HTTP dua proses dan Redis](capacity-wave11.md). Hasil lokal belum mengesahkan kapasitas produksi.

Gelombang 12 · [Pengurangan 600 eksekusi SQL dan uji HTTP lokal](capacity-wave12.md). Peningkatan beban tetap tertahan.

Gelombang 13 · [Mesin kalender dan pengukuran HTTP dengan peluncur tetap](perf-wave13.md). Uji ekspansi masih ditahan.

Gelombang 14 · [Latensi HTTP, koneksi dan pengukuran kebijakan berpasangan](perf-wave14.md). Uji ekspansi tetap ditahan.
