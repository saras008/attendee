# Pembagian kerja implementasi

[Prioritas produksi dan ketahanan](readiness/index.md) · Rilis ditahan. 45 dari 114 tiket selesai secara lokal, 69 tersisa.

**Pembaruan 31 Desember 2026** · [28, 29, 30, 34 dan 36 lulus lokal](fase-3/gelombang-28-36.md). [31, 32, 33, 35 dan 37 lulus lokal](fase-3/gelombang-31-37.md). [38–41 lulus lokal](fase-4/matriks-38-41.md). [42–46 lulus lokal](fase-4/operasional-42-46.md). Saat penutupan Fase 4 tersisa 70 tiket lintas fase. Bagian berikut mencatat kondisi awal.

[Antrean per tiket](antrean-agen.md) · [Pelacak dan bukti](implementation-progress.md) · [Prasyarat](dependency-map.md) · [Fase 3](fase-3/persiapan.md)

Pada pembagian awal, 89 dari 114 tiket masih terbuka. Empat jalur teknis menangani 77 tiket. Dua belas tiket memerlukan keputusan atau verifikasi manusia. Jumlah tiket tidak menunjukkan lama pengerjaan. Penanggung jawab mengoordinasikan hasil akhir satu tiket dan dapat meminta bantuan lintas jalur.

| Jalur | Tugas paralel pertama pada [28](issues/28-attendance.md) | Sesudah 28 lulus dan triage selesai |
|---|---|---|
| Attendance | Pencocokan penugasan masuk dan pulang, pengiriman ulang, tanggal awal shift malam | [29](issues/29-policy.md) · Kebijakan efektif dalam layanan absensi |
| Shifts | Tabel kehadiran dan panel detail web. Pastikan dua baris milik orang yang sama membuka catatan yang benar | [30](issues/30-detail.md) · Matriks dan panel web |
| Signals | Agregasi ringkasan. Bedakan jumlah orang dan penugasan per tanggal | [36](issues/36-leave.md) · Saldo cuti dan kebutuhan lokasi lintas periode |
| Koordinator | API daftar, detail dan upaya yang ditolak, isolasi organisasi, integrasi, pemeriksaan tipe dan bukti | [34](issues/34-sync.md) · Sinkronisasi, deduplikasi dan pemulihan antrean |

## Cara melanjutkan

1. Ambil satu tiket per jalur yang prasyaratnya terpenuhi. Jika jalur tertahan, pekerjaan independen mencakup [69](issues/69-contract.md) atau pemeriksaan lokal [100](issues/100-hard.md). Evaluasi dahulu spesifikasi berlabel needs-triage, termasuk [89](issues/89-worker.md), [101](issues/101-metrics.md) dan [107](issues/107-pipeline.md).
2. Tetapkan satu penulis per berkas sebelum mulai. Untuk 28, Attendance menangani layanan absensi, Shifts menangani direktori web attendance/live, Signals menangani dashboard_summary dan koordinator menangani pengujian API serta dokumen. Pisahkan berkas uji. Koordinator mengurutkan perubahan skema, migrasi, kontrak API dan tipe bersama jika diperlukan.
3. Setiap agen melaporkan skenario, berkas, perintah, hasil, risiko dan dependensi tersisa. Pakai data sintetis dan basis data terisolasi per proses. Pertahankan perubahan lokal yang ada. Tidak ada aktivasi, pengiriman eksternal atau keputusan pemilik melalui pembagian ini.
4. Koordinator memeriksa perubahan gabungan, mengulang regresi lintas jalur dan menautkan bukti pada tiket. Buka dependensi sesudah kriteria tiket terpenuhi. Uji parsial tidak mengubah tiket menjadi lulus lokal.
5. Perbarui [antrean](antrean-agen.md) dari akar proyek dengan `python3 .scratch/dashboard-produksi/bagi_tugas.py` setelah perubahan status. [Skrip](bagi_tugas.py) membaca tiket dan pelacak serta memeriksa penanggung jawab dan prasyarat. Skrip hanya menulis daftar kerja. Agen berikutnya dijalankan saat putaran implementasi berikutnya dimulai.

## Keputusan manusia

[03](fase-2/matriks-03.md) tetap usulan. [10](issues/10-privacy.md) memerlukan pengesahan retensi dan [14](issues/14-bio.md) memerlukan bukti lapangan. Gerbang Driver, tarif, pembayaran, pemulihan, UAT, pilot dan rilis berada di jalur manusia pada antrean. Agen dapat menyiapkan bukti sintetis untuk peninjauan. Pemilik kewenangan mencatat keputusan aktual.
