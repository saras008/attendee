# Audit rilis mobile · Gelombang 18

**Tahan pilot dan distribusi.** Pada 2 Januari 2027 WIB, profil standar 1.000 akun belum lulus. Checkout API dan mobile belum bersih. Revisi mobile 26d28ea cocok dengan referensi di API 86b6f0a, tetapi perubahan lokal belum menjadi pasangan rilis resmi. Tidak ada deployment, publikasi, perubahan DNS atau pengiriman diagnostik ke vendor.

| Indikator | Hasil |
|---|---:|
| Implementasi utama | 36/38 (94,7%) |
| Tes langsung lulus secara kumulatif | 34/38 (89,5%) |
| Syarat pilot disahkan | 0/8 |
| Syarat perluasan disahkan | 0/4 |

[Matriks 39 tiket](matrix-wave18.csv) memakai dasar [audit 15](regression-wave15.md). Klasifikasi yang tidak terdampak dipertahankan. Tiket 28 merupakan inventaris. Kode 11 dan 38 masih parsial. Tes 04, 34, 35 dan 38 tetap pendukung. Dua putaran profil pool API tidak menggantikan kualifikasi standar. Persentase mengukur tiket dengan bukti, bukan cakupan baris, persentase kesiapan kode seluruh kriteria atau peluang keberhasilan deployment.

## Bukti dan batas

- [Sinkronisasi](sync-wave18.md) dan [akses database](db-wave18.md) lulus dua dan tujuh tes terarah pada PostGIS sementara. Keduanya mencakup satu skenario yang sama. Delapan temuan Ruff lama tersisa pada dua berkas terkait sesi. Tidak ada migrasi baru untuk optimasi ini.
- [Kapasitas](perf-wave18.md) menunjukkan lebih sedikit SQL dan perbedaan latensi antarprofil. Kualifikasi standar gagal dua kali. Uji tingkat lebih besar tidak dijalankan.
- [Diagnostik](crash-wave18.md) lulus 23 tes dan analisis Flutter. Pengiriman Crashlytics native belum aktif. Persetujuan privasi dan validasi target QA masih diperlukan.
- Rangkaian unit lulus 112 tes Python utama dan 12 tes alat mobile. Checks lulus dua tes startup serta 24 tes alat dan kontrak. Deployment lulus 14 tes unit serta 15 tes Compose dengan satu peringatan. Lima tes pemeriksa audit lulus. Regresi penuh terakhir ada pada [gelombang 17](regression-wave17.md). Tidak semua 1.071 kasus diulang setelah optimasi.
- Kedua [arsip serah terima](handoff-wave17.md) cocok dengan checksum yang diterbitkan. Keduanya berisi panduan dan materi latihan. Gunakan kandidat resmi untuk UAT 14 peserta.
- Pemeriksaan register 34 lokal saja menghasilkan hold dengan 51 penanda masukan dan bukti yang belum lengkap. Ini termasuk keluaran CI, pasangan staging, UAT, operasi dan tujuh persetujuan. Jumlah tersebut tidak mewakili 51 cacat aplikasi. Belum ada bukti baru untuk DNS, TLS, browser fisik, 2FA publik atau pemulihan lintas host.

## Langkah sebelum rilis

1. SRE mengulang profil standar di host khusus dengan pengukuran waktu antrean dan pembukaan koneksi. Pertahankan batas 60 detik serta uji pengulangan. Gunakan jadwal pengujian di [laporan performa](perf-wave18.md).
2. Engineering menyiapkan checkout bersih dan bukti pipeline untuk revisi yang ditinjau. Privasi dan QA meninjau integrasi diagnostik sebelum menghubungkan target staging.
3. Setelah prasyarat eksternal tersedia, Ops memverifikasi domain dan login pertama melalui proxy sebenarnya, backup, pemulihan dan alarm. QA serta HR menguji perangkat serta UAT. Lengkapi [checklist](production-checklist.md) dan keputusan resmi sebelum memulai pilot 14 hari.

## Verifikasi lokal

Jalankan dari akar repositori. Pemeriksa membaca hasil lokal, membuat ulang sidik sumber benchmark dan memeriksa arsip. Kode keluar nol hanya menyatakan audit bisa dijalankan. Lihat nilai JSON untuk status hold.

```sh
.venv/bin/python .scratch/mobile-produksi/audit_wave18.py
.venv/bin/python -m unittest discover -s .scratch/mobile-produksi -p test_audit_wave18.py
bash scripts/mobile-regression.sh unit
bash scripts/mobile-regression.sh checks
bash scripts/mobile-regression.sh deployment
```
