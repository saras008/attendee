# Identitas organisasi dan kontak lokasi

31 Desember 2026 · basis API 0bab090 dan mobile 26d28ea dengan perubahan lokal. Codex · [konfigurasi 19](verification-19.md) dan [navigasi 06](verification-06.md). Status berjalan.

## Hasil implementasi

Gunakan Aplikasi Mobile pada lingkup organisasi. Masukkan nama tampilan, warna gelap #RRGGBB, nomor HR dan logo PNG statis maksimal 24 KiB serta 256 × 256 piksel. Pada lingkup lokasi gunakan nomor bantuan operasional dan nomor darurat. Masukkan 3 hingga 15 angka dengan awalan + opsional. Jalankan simulasi, verifikasi dan tinjauan mengikuti tiket 19. Kosongkan pilihan untuk kembali ke bawaan. Nama, logo dan warna dibatasi ke organisasi, bantuan operasional serta darurat dibatasi ke lokasi. Beberapa lokasi efektif sekaligus menyebabkan nomor lokasi tidak ditampilkan. Pengumuman tetap melalui modul pengumuman yang mengikuti izin dan lingkup server.

Server memeriksa ukuran dan dekode PNG, tipe nilai serta rasio warna minimal 4,5 terhadap putih. Revisi menyimpan gambar inline. Jejak tinjauan dan audit memakai hash logo agar tidak merekam isi gambar. Tidak ada URL logo eksternal atau skema baru. Android memeriksa ulang sumber konfigurasi. Nama tampil pada header dan Profil. Aksen warna diterapkan pada bidang logo header. Bila warna tidak valid, bidang kembali ke warna bawaan. Logo tidak valid kembali ke inisial. Kontak di Profil dapat membuka dialer tanpa langsung menelepon. Cache gambar dilepas ketika logo berganti atau widget akun dibuang. Data konfigurasi mengikuti siklus pemuatan ulang lima menit dari tiket 10. Notifikasi pribadi tetap melalui lonceng dan pintasan Notifikasi tim hanya untuk pengelola tim.

## Verifikasi yang dapat diulang

```sh
.venv/bin/python -m unittest tests.test_mobile_branding
scripts/test-isolated.sh tests/test_mobile_config.py -k 'test_config or test_active_mobile_session'
(cd frontend && npm test -- src/components/settings/mobile-settings.test.tsx && npx eslint src/components/settings/mobile-settings.tsx src/components/settings/mobile-settings.test.tsx && npx tsc --noEmit)
(cd mobile && flutter test --no-pub -r expanded test/core/identity/mobile_brand_test.dart test/features/home/app_shell_test.dart test/features/emergency/emergency_call_test.dart)
```

Dua tes Python lulus untuk batas warna, validasi PNG serta pemisahan lingkup. Dua tes API di PostGIS sekali pakai lulus dengan dua peringatan deprekasi. Tiga tes web lulus termasuk pergantian organisasi ke lokasi, serta pemeriksaan TypeScript dan ESLint. Ruff dan analisis Dart terfokus bersih. Tes shell pertama menemukan judul Tim Saya tetap muncul ketika peran berpindah karena notifikasi pribadi dapat diakses semua pengguna. Akses pintasan tim telah dibatasi kembali. Uji ulang Flutter lulus 20/20 termasuk pergantian peran, organisasi dan lokasi, kontras, fallback logo pada tema terang dan gelap serta dialer tiruan.

## Batas

Gunakan dua akun sintetis pada dua organisasi dan dua lokasi berbeda untuk UAT staging. Ganti sesi dan penugasan, periksa konten pemberitahuan, nomor yang dibuka di dialer, logo valid dan rusak, layar sempit, mode gelap, refresh dan kegagalan koneksi. Jangan menelepon atau menyimpan nomor asli. Periksa masa berlaku konfigurasi dan pencabutan hak di staging. Tidak ada kontak langsung, publikasi, atau pengujian fisik pada langkah ini.
