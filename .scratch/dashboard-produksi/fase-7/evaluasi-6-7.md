# Evaluasi penutupan Fase 6 dan 7

**Keputusan lokal · Kedua fase masih terbuka.** Basis 86b6f0a dengan perubahan kerja. Empat jalur memeriksa data sintetis. Tidak ada aktivasi, notifikasi eksternal, pengiriman kredensial atau persetujuan produksi. [Pelacak](../implementation-progress.md) tetap mengikuti nomor fase pada rencana awal. [Syarat penerimaan](../acceptance-criteria.md) dan Q200 tetap berlaku.

## Bukti putaran ini

| Tiket | Kesimpulan |
|---|---|
| [67](historis-67.md) | Rekap yang dahulu kehilangan dua hari sesudah mutasi mempertahankan dua kewajiban di lokasi lama dan satu di lokasi baru. Dua sif dapat mewakili satu hari hadir. Data lama tanpa riwayat perlu direkonsiliasi. Tiket 67 dan 68 tercatat di Fase 8 dan sudah didahulukan. |
| [70](pic-70.md) | Akun eksternal tidak menambah karyawan. PIC mengajukan, admin memverifikasi dan dapat mencabut. Pengajuan administratif langsung dapat diproses admin yang sama. Satu kontrak per akun baru. Finance dan Auditor hanya baca tanpa hak ekspor otomatis. |
| [72](akhir-72.md) | Pengingat, perpanjangan dengan persetujuan terpisah, pembatasan tugas dan akhir akses langsung teruji. Penyelesaian umum berdurasi 30 hari secara bawaan, hanya metadata dan pengaduan publik yang diizinkan. Kontrak berakhir dipertahankan dan layanan baru membutuhkan kontrak baru. Ketentuan ini menggantikan contoh lama mengaktifkan kembali kontrak kedaluwarsa pada [77](kontrak-69-77.md). |
| [74](verifikasi-74.md) | Tiga kelompok P0 teruji sebagian. Persetujuan lapangan dan uji perangkat masih terbuka. |

## Verifikasi lanjutan 74

- **Penempatan**. [Uji posisi](../../../tests/test_driver_positions.py) mencakup pemindahan 50 orang, organisasi kontrol, 11 keterisian oleh 9 orang unik, kelebihan kapasitas, transaksi aktif dan SIM kedaluwarsa. Verifikasi kebijakan turunan, template dan pergantian antarserver tetap diperlukan untuk pilot.
- **Hari kerja**. [Uji alur](../../../tests/test_driver_outsourcing.py) membuktikan SIM kedaluwarsa menahan mulai tugas tanpa menghalangi pulang. Pengingat 15/30/60 menit tidak berganda. BKO mengikuti persetujuan PIC, HR dapat meninjau lembur pada cutoff tanpa melewati pemeriksaan berikutnya. Hari kerja berturut-turut dihitung per tanggal kerja, tanpa catatan ditolak. Ambang opsional 2–31 hari merupakan pilihan implementasi. Kosong berarti nonaktif. Uji tambahan pada tugas nyata tetap diperlukan.
- **Bukti sakit**. HR organisasi atau Super Admin selain pemohon mencatat penerimaan melalui halaman cuti bersama. Dokumen medis tetap di saluran resmi organisasi. Sistem menyimpan waktu dan jejak audit tanpa berkas medis, tidak memberi persetujuan otomatis. [Uji API](../../../tests/test_leave_api.py) memeriksa lintas organisasi, pemohon, pengulangan dan status. Sakit yang belum diputuskan pada hari terjadwal tanpa kehadiran menahan rekap Driver agar tidak salah dianggap alpa.
- **Portal dan rekap**. Draf otomatis teruji dengan peran PostgreSQL sementara yang menerima izin tabel worker. Worker mendapatkan INSERT pada driver_files, tanpa UPDATE kontrak. Kunci transaksi yang sama dipakai worker dan API. Draf tidak diterbitkan otomatis. Pengingat PIC mengikuti daftar pilot. Hanya dokumen yang diizinkan mengikuti alur rekap. Uji ini belum mengukur RLS dan failover penuh dua mesin.
- **Uji lapangan**. Flutter mendeteksi macOS dan Chrome saja. Jalankan [panduan](../../../docs/driver-rollout.md) dengan akun sintetis pada Android dan iOS, periksa luring, GPS, biometrik yang disahkan, SOS, pencabutan sesi dan pergantian sif. Catat versi, hasil, latensi dan penerima persetujuan. Pertahankan daftar pilot produksi kosong.

## Keputusan per fase

Fase 6 memiliki 17 tiket. Dua belas lulus lokal tanpa penghambat khusus yang tercatat. Lima belum dapat ditutup. Tiket 58 memerlukan pengesahan retensi 10. Tiket 60 memerlukan pengukuran SOS ujung ke ujung dengan sasaran lima detik. Tiket 64 memerlukan kamera fisik dan sinkronisasi dua anggota. Tiket 66 dan 74 memerlukan penerimaan P0 Driver di atas.

Fase 7 memiliki 11 tiket. Tiket 69–73 memiliki bukti lokal. Enam belum selesai. Urutan berikut menjaga dependensi.

1. Kerjakan [78](../issues/78-sla.md), [80](../issues/80-request.md), [81](../issues/81-feedback.md) dan [82](../issues/82-documents.md) secara paralel setelah meninjau batas cakupan. Lanjutkan [79](../issues/79-forecast.md) setelah 78.
2. [86](../issues/86-dispute.md) bergantung pada 82 dan [85](../issues/85-invoice.md) di Fase 9. Jalur penagihan mengikuti 83 → 84 → 85. Tiket 84 juga bergantung pada pengesahan 03 dan hasil 78. Pertahankan 86 terbuka. Pemilik rencana perlu meninjau pemindahan 86 atau menerima penutupan bertahap sebelum menyatakan Fase 7 selesai.
3. Belum memulai pekerjaan Fase 8 lain atau mengubah penomoran fase.

## Pengujian dan pemulihan

Kelompok uji saling tumpang tindih. Integrasi PostGIS 16 sementara melalui scripts/test-isolated.sh lulus 10 tes lintas tiket dan 15 regresi cuti, Driver dan PIC. Regresi Driver tambahan lulus 12 tes. TypeScript dan 51 tes web lulus. Konfigurasi sintetis Compose produksi lulus 15 tes, topologi cluster lulus 13 tes. Tidak ada pengujian beban atau deployment baru. Pemeriksaan Ruff terarah lulus untuk impor dan nama tidak terdefinisi. Pemeriksaan keseluruhan berkas lama masih menandai gaya penulisan dan penggunaan Depends sebagai nilai bawaan.

Migrasi 0126_pic, 0127_renew dan 0128_sick_receipt diuji sampai head, turun ke 0125_contract, lalu naik kembali di database kosong. Daftar tabel aktual sesuai metadata ORM dan daftar hak database. Sebelum rilis, uji pemulihan cadangan staging, pasang migrasi serta jalankan kembali pemberian hak database. Samakan konfigurasi kedua API dan worker primer. Pembatasan pilot tetap nonaktif secara bawaan. Saat insiden, hentikan pengalihan baru, tahan penerbitan dan akses portal terdampak, pertahankan layanan darurat, kunci periode dan bukti, lalu gunakan pemulihan versi kompatibel. Jangan menurunkan skema yang memiliki riwayat.
