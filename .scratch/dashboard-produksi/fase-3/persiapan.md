# Persiapan Fase 3 · Kehadiran, pengecualian dan rekonsiliasi

**Pembaruan 31 Desember 2026** · [28, 29, 30, 34 dan 36 lulus lokal](gelombang-28-36.md). [31, 32, 33, 35 dan 37 lulus lokal](gelombang-31-37.md). Tersisa 79 tiket lintas fase. Bagian berikut mencatat kondisi awal.

**[28](../issues/28-attendance.md) dalam [verifikasi lokal parsial](penugasan-28.md).** Prasyarat [22](../fase-2/penempatan.md) memiliki bukti lokal. Gunakan peran yang sudah ada, PostGIS terisolasi dan data sintetis. [Evaluasi Fase 2](../fase-2/penutupan.md) belum menutup fase. Tidak ada tiket Fase 3 yang dinyatakan selesai lewat persiapan ini.

## Urutan berdasarkan dependensi

| Urutan dan tiket | Prasyarat langsung | Bukti minimal yang dicari |
|---|---|---|
| A · [28](../issues/28-attendance.md) P0 | 22 | Dua shift berurutan milik satu orang menghasilkan dua catatan terpisah. Shift malam mengikuti tanggal awal. |
| B · [29](../issues/29-policy.md) P0 | 28 | Perubahan aturan di tengah shift tidak menulis ulang hasil lama. Cuti sah tidak menjadi alpa. |
| B · [30](../issues/30-detail.md) | 28, 16 | Matriks menampilkan kedua penugasan. Bukti, foto dan skor dibatasi server. |
| B · [34](../issues/34-sync.md) P0 | 13, 28 | Koneksi putus dan pengiriman ulang tidak menggandakan catatan. Uji tepat 24 jam, sesudah batas, dan kebijakan lebih pendek. |
| B · [36](../issues/36-leave.md) P0 | 28 | Cuti lintas tahun, pembatalan dan saldo menurut tanggal setempat tanpa menurunkan kebutuhan lokasi. |
| C · [31](../issues/31-exception.md) | 29 | Gangguan GPS berkelompok diarahkan ke tinjauan teknis tanpa sanksi otomatis. |
| C · [32](../issues/32-review.md) P0 | 29, 08 | Pisahkan pulang kosong dari perubahan waktu yang sudah tercatat. Tolak persetujuan sendiri dan keputusan kedua atas versi usang. |
| D · [33](../issues/33-bulk.md) | 32 | Pratinjau 150 kasus, sisihkan konflik identitas dan buktikan hasil setiap baris. |
| D · [35](../issues/35-clarify.md) | 32 | Klarifikasi untuk periode terkunci membuat revisi dan mempertahankan hasil final. |
| D · [37](../issues/37-reconcile.md) P0 | 32, 34, 36 | Jam pulang hilang memblokir periode dan keluaran terkait. Resolusi yang sah menghapus penghambat yang tepat. |

## Paket pertama untuk 28

1. Buat dua organisasi, dua lokasi berzona waktu berbeda dan satu karyawan dengan dua penugasan pada hari yang sama. Tambahkan satu shift melewati tengah malam serta mutasi efektif hari berikutnya.
2. Catat ID penugasan, ID catatan, tanggal bertugas dan zona lokasi pada masuk, pulang, tabel dan matriks. Cocokkan hasil berdasarkan penugasan, termasuk sesudah mutasi. Pastikan akses organisasi lain ditolak.
3. Ulangi kiriman dengan kunci sama dan kiriman pulang bersamaan. Periksa bahwa jumlah catatan tidak bertambah dan bukti awal tetap tersedia. Jangan menggabungkan catatan lama yang ambigu secara otomatis.
4. Uji gangguan, pemulihan dan pengulangan pada salinan sintetis. Tahan perubahan bila ada kehilangan data, pembacaan lintas lingkup, atau perubahan periode final. Tautkan hasil ke tiket sebelum membuka pekerjaan yang bergantung pada 28.

## Pemeriksaan awal

Codex, 31 Desember 2026, salinan kerja 0bab090 dengan perubahan lokal. Uji terisolasi pada PostGIS sementara dengan data sintetis. Jalankan dari akar proyek dengan Docker tersedia.

```sh
scripts/test-isolated.sh tests/test_attendance_units.py tests/test_policy_runtime.py tests/test_leave_api.py tests/test_attendance_continuity.py tests/test_attendance_recovery.py
```

Hasil pertama 42 lulus dan 3 gagal. Tiga kasus [kebijakan](../../../tests/test_policy_runtime.py) mencoba membuka sesi tanpa penugasan, padahal tujuannya memeriksa sesi biometrik usang, batas waktu offline lima menit dan jalur GPS tanpa biometrik. Sesi ditolak sebelum masuk skenario. Pada kasus offline, tes langsung membaca ID yang tidak ada. Penyiapan ketiga kasus sekarang membuat penugasan eksplisit di lokasi sintetis dan memakai tanggal bertugas Asia/Jakarta. Uji offline juga memeriksa status 201 sebelum membaca ID. Tidak ada perubahan pada aturan aplikasi. Uji ulang terfokus lulus 11 dari 11.

| Sumber | Cakupan bukti yang tersedia |
|---|---|
| [Perhitungan](../../../tests/test_attendance_units.py) | Batas pulang shift malam, jeda, toleransi dan geofence |
| [Kebijakan](../../../tests/test_policy_runtime.py) | Aturan penugasan malam, GPS, sesi usang, jalur alternatif dan batas offline |
| [Cuti](../../../tests/test_leave_api.py) | Pengajuan, persetujuan, pembatalan dan alokasi lintas tahun |
| [Kontinuitas](../../../tests/test_attendance_continuity.py) | Gangguan, pengiriman ulang, duplikasi, lingkup dan tinjauan independen |
| [Pemulihan](../../../tests/test_attendance_recovery.py) | Pembatasan tanpa jadwal, bukti dan pengajuan pulang kosong |

Paket awal tidak membuktikan dua penugasan berurutan pada matriks web, uji perangkat fisik, atau kelulusan periode payroll dan billing. Simpan hanya ID sintetis dan ringkasan hasil. Jangan melampirkan token, foto atau koordinat nyata.

**Pengulangan akhir paket awal** menghasilkan 45 dari 45 uji lulus dalam 111,52 detik dengan 22 peringatan. Tinjau peringatan kompatibilitas dependensi saat pemutakhiran. Hasil ini tidak dihitung sebagai kelulusan tiket 28–37.
