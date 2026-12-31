# Kriteria penerimaan

## Pengukuran pilot

Hitung per build dan lokasi serta keseluruhan. Laporkan ukuran sampel dan periode. Hitung agregat dari jumlah kejadian asli. Untuk P95 urutkan durasi dan ambil observasi ke atas pada posisi 0,95 × jumlah sampel. Data kosong, sumber terputus atau hasil belum dapat direkonsiliasi berstatus belum terbukti.

| Indikator | Cara mengukur | Target |
|---|---|---|
| Sesi bebas crash | Sesi tanpa crash dibagi sesi terukur, cantumkan cakupan diagnostik | ≥99,5% |
| Pengiriman valid | ID absensi valid unik diterima server dibagi seluruh ID valid yang diajukan, termasuk yang belum terkirim saat tenggat. Gabungkan retry. Catat penolakan bisnis terpisah | ≥99% |
| Bukti dan transaksi | Cocokkan manifest bukti, ID lokal, penerimaan, catatan server dan hasil pemulihan. Audit konflik per penugasan | 0 hilang dan 0 transaksi ganda |
| Isolasi | Pengujian negatif baca, tulis, unduh, notifikasi dan antrean dengan dua organisasi sintetis | 0 akses lintas organisasi tanpa izin |
| Beranda | Peluncuran normal sampai tindakan utama dapat digunakan | P95 ≤3 detik |
| Sinkronisasi | Jaringan kembali saat aktif sampai server menerima tiap transaksi layak kirim. Pisahkan waktu pemeriksaan manusia. Catat kegagalan dan timeout | P95 ≤60 detik |
| Kualitas rilis | Cocokkan tiket dan insiden terbuka dengan daftar uji | 0 SEV-1 atau SEV-2 sebelum massal |

Contoh pemeriksaan hitungan dengan data sintetis — dari 100 pengajuan valid unik, 99 diterima dan 1 gagal menghasilkan 99%. Sepuluh retry pada pengajuan yang sama tidak mengubah penyebut. Satu bukti hilang tetap menggagalkan rilis meskipun rasio sukses tercapai.

## Kriteria teknis lain

- Pada RAM 3 GB, ukur P95 membuka kamera ≤2 detik dan kompresi ≤3 detik. Catat RAM normal ≤250 MB, unduhan per perangkat ≤50 MB dan selisih baterai ≤5 poin persentase selama 8 jam ringan dibanding kondisi kontrol yang setara. Laporkan perjalanan GPS terpisah.
- Target rata-rata foto 250–500 KB bila memungkinkan. Uji batas adaptif 1600 piksel dan 1 MiB, nomor bukti, orientasi dan keterbacaan watermark sesuai ADR 0025.
- Alur normal maksimal 15 detik dari tombol absen sampai konfirmasi server dengan jaringan dan cahaya baik. Catat kondisi dan pisahkan percobaan gagal.
- RPO diukur dari simulasi bencana ke titik data terakhir yang dapat dipulihkan. RTO dari awal gangguan sampai layanan dan integritas terverifikasi. Target ≤15 menit dan ≤2 jam. Seluruh transaksi kritis terkonfirmasi harus tetap dapat direkonsiliasi.
- UAT menghitung tugas rutin yang berhasil tanpa arahan dibagi seluruh percobaan rutin yang dijadwalkan. Laporkan pengulangan terpisah. Semua tugas kritis lulus dan ≥95% tugas rutin mandiri.

## Bukti setiap tiket

Sertakan versi, lingkungan, perangkat, skenario dan hasil aktual, pembanding target, pemeriksa, dependensi serta tautan artefak tersanitasi. Jika skema berubah, sertakan hasil migrasi dan pemulihan. Jika tidak relevan, tulis alasan. Gunakan [progres](progress.md).
