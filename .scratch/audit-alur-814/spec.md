# Audit alur Smart Attendance

Audit statis atas kode lokal, termasuk perubahan yang belum dikomit. Skenario pada tiket adalah rancangan uji regresi dan belum dijalankan secara end-to-end. Prioritas mengikuti dampak pada pekerjaan pengguna.

## Temuan

1. **Tinggi** — [Tugas Cleaning hilang setelah tengah malam](issues/01-cleaning-malam.md)
2. **Tinggi** — [Tautan tinjauan absensi membuka cuti](issues/02-review-absensi.md)
3. **Tinggi** — [Pengajuan sendiri dapat hilang dari daftar mobile](issues/03-cuti-terpotong.md)
4. **Sedang** — [Mobile melewatkan absensi bertanggal besok](issues/04-absensi-aktif.md)
5. **Sedang** — [Mobile hanya memuat 100 tinjauan terbaru](issues/05-antrean-absensi.md)
6. **Sedang** — [Pengumuman wajib dapat hilang dari kotak masuk](issues/06-pengumuman.md)
7. **Sedang** — [Pilihan lokasi pengumuman berhenti di 100](issues/07-lokasi-pengumuman.md)
8. **Sedang** — [Detail dari dashboard mengabaikan filter cuti](issues/08-filter-cuti.md)
9. **Sedang** — [Batas pembatalan cuti berbeda menurut zona perangkat](issues/09-zona-cuti.md)
10. **Kebijakan** — [Semua hari cuti lintas tahun dibebankan ke tahun mulai](issues/10-kuota-tahunan.md)

## Hasil perbaikan lokal

Kesepuluh temuan sudah ditangani di kode lokal. Lihat bagian Comments setiap tiket. Terapkan API sebelum web dan mobile agar parameter baru dikenali. Tidak ada perubahan skema. Pembagian cuti per tahun kalender adalah asumsi yang perlu dikonfirmasi HR dan memengaruhi saldo hasil perhitungan data lama.

| Pemeriksaan ulang | Hasil |
|---|---|
| Vitest | 185 lulus |
| Flutter | 160 lulus |
| API PostGIS | 73 tes unik lulus |
| TypeScript dan ESLint berkas web terkait | Lulus |
| Flutter analyze | 1 peringatan dan 9 informasi pada berkas di luar perubahan |

Tes API mencakup absensi, kontinuitas, Cleaning, cuti, pengumuman dan lokasi. Sebanyak 64 tes lulus pada rangkaian awal terisolasi, 12 tes cuti termasuk 11 pengulangan lulus setelah perubahan kuota, serta 8 tes lokasi lulus. Percobaan dengan konfigurasi lokal sebelumnya gagal akibat pengikatan perangkat. Pengujian ulang memakai konfigurasi fixture tanpa .env dan PostGIS sementara yang sudah dihentikan. Belum ada pengujian perangkat fisik atau alur ujung ke ujung di lingkungan operasional.

## Pemeriksaan awal sebelum perbaikan

Web 183 tes lulus, Flutter 156 lulus, API 11 tes unit absensi lulus. Dua tes yang memakai seed database dikecualikan. Koneksi tes unit diarahkan ke port lokal tanpa layanan. Tidak ada migrasi atau pengujian terhadap database operasional.

Pencocokan pola path pada dua katalog endpoint terhadap 318 path OpenAPI tidak memeriksa metode HTTP, isi payload, atau semua URL dinamis. Dua deklarasi tanpa pasangan tidak ditemukan dipakai untuk permintaan aktif, yaitu cleaning/standards dan verificationSession(id). Rute autentikasi lokal Next.js ditangani terpisah.

Pemeriksaan tambahan mencakup pergantian hari patroli, izin perjalanan offline driver, matriks shift dan roster. Patroli sudah menyertakan putaran kemarin yang belum berakhir (app/guard/service.py baris 1756–1758). Tidak ada verifikasi perangkat fisik, GPS, kamera, biometrik, integrasi PostGIS, atau pengiriman ulang jaringan nyata. Billing, portal klien, laporan dan administrasi belum diuji menyeluruh.
