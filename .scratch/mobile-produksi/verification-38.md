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
