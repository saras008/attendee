# UAT staging untuk tiket 33

**Belum dijalankan.** QA dan HR menyiapkan 14 peserta dengan akun sintetis di dua organisasi, dua lokasi, dua shift terpisah dan shift malam. Gunakan kandidat staging yang sama dan catat versi API, revisi mobile, versi Android, model, RAM, zona waktu, skenario, pengaturan dan hasil aktual di register bukti internal tersanitasi. Jangan simpan identitas peserta, token, foto, koordinat atau nomor telepon di lembar ini. Laksanakan SOS hanya dengan operator uji tanpa panggilan sesungguhnya. Latihan pemulihan T20 tetap pada infrastruktur uji terpisah.

## Membuat lembar hasil

Dari akar proyek, tetapkan APK ke jalur berkas staging yang telah disetujui dan cocokkan hash dengan verification.json. Hindari APK simulasi tiket 01. Gunakan perintah berikut dalam satu sesi. Templat hanya dibuat jika berkas belum ada.

```sh
candidate="staging:$(shasum -a 256 "$APK" | awk '{print $1}')"
python3 scripts/mobile_uat.py init "$candidate" .scratch/mobile-produksi/results-33.csv
```

Hash mengikat deklarasi hasil ke satu APK. QA tetap harus memastikan APK terpasang dan versi layanan serta konfigurasi konsisten. Di T16 mulai dari build lama dan jadikan kandidat tadi sebagai tujuan pembaruan. Ketika kandidat berubah, simpan lembar lama dan buat lembar baru dengan nama berbeda.

## Jadwal tetap

QA menjalankan T01–T20 termasuk tambahan T11a. [Matriks](test-matrix.md) menjelaskan tindakan dan hasil wajib. Gunakan [lembar perangkat](physical-checklist.md) untuk pengujian lapangan. Peserta menjalankan satu skenario kritis sesuai peran dan dua tugas rutin berikut. Sampaikan tujuan sebelum memberi arahan dan catat bantuan. Uji tanpa orang lain melihat informasi peserta.

| Peserta | Kritis | U1 | U2 |
|---|---|---|---|
| Security-1 sampai 3 | R1 | Temukan titik patroli berikutnya | Buka riwayat patroli |
| Cleaning-1 sampai 3 | R2 | Temukan tugas per area | Periksa hasil inspeksi |
| Driver-1 sampai 2 | R3 | Saat kendaraan berhenti, buka order berikutnya | Periksa riwayat perjalanan |
| Staff-1 sampai 2 | R4 | Temukan bukti shift malam | Buka panduan bantuan |
| Supervisor-1 sampai 2 | R5 | Buka jadwal pribadi | Temukan pengajuan dalam lingkup tim |
| HR-1 sampai 2 | R6 | Cari status perangkat akun sintetis | Periksa riwayat keputusan |

Jadwal dua tugas rutin per peserta adalah rancangan lokal untuk Q72. HR perlu memeriksanya sebelum pelaksanaan. Sesuaikan skenario bila fitur tidak tersedia pada penugasan uji sebelum membekukan jadwal. Jangan mengurangi penyebut setelah mulai.

## Pencatatan dan penilaian

- Pertahankan candidate, participant, task dan attempt. Isi seconds dalam detik bulat positif. Isi result dengan pass atau fail, help dan blocker dengan yes atau no. Isi evidence dengan kode unik seperti EV-0001 yang menunjuk register bukti. Gunakan kode baru untuk setiap percobaan.
- Isi device berdasarkan profil uji fisik. Cakup android7-2to3, entry-3, mid-4to6, high-8plus dan aggressive pada percobaan pertama R1–R6. Gunakan web hanya untuk HR atau QA pada T03, T18 dan T20. Periksa Android 7 dan pembatasan baterai nyata secara terpisah dari klasifikasi tertulis.
- Untuk pengulangan, salin baris dengan attempt berikutnya secara berurutan. Jangan timpa kegagalan awal. Laporkan penghalang sekalipun berhasil setelah dibantu. Jika tugas kritis gagal atau ada penghalang, tahan kandidat, perbaiki dan lakukan penilaian ulang terdokumentasi.

```sh
python3 scripts/mobile_uat.py check "$candidate" .scratch/mobile-produksi/results-33.csv
```

Kode keluar 2 menunjukkan data tidak sah atau belum lengkap. Kode 1 berarti ambang gagal. Kode 0 berarti kriteria numerik lembar terpenuhi. Seluruh 35 tugas kritis harus berhasil, tidak ada penghalang dan minimal 27 dari 28 percobaan rutin pertama mandiri. Pengulangan dilaporkan terpisah. Pemeriksa tidak membuktikan keaslian bukti atau menilai kualitas observasi. QA dan HR wajib meninjau bukti dan prasyarat sebelum keputusan pilot tiket 34.
