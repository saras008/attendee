# Tiket 08 · Persetujuan independen

31 Desember 2026 · Salinan kerja 0bab090 dengan perubahan lokal. Verifikasi sintetis oleh Codex. [Tiket](../issues/08-dual.md) · [Migrasi](../../../migrations/versions/0096_independent_review.py) · [Layanan](../../../app/services/independent_review.py) · [Panel](../../../frontend/src/components/settings/critical-reviews.tsx) · [Uji](../../../tests/test_independent_review.py)

## Alur

Sebelumnya tagihan berstatus pending_approval dapat diputuskan oleh pembuat yang juga memegang peran penyetuju. Pemeriksaan edisi membandingkan pemeriksa terakhir, sehingga identitas pengaju perlu diperiksa terpisah.

1. Jalankan tindakan yang diizinkan. Untuk tindakan yang memerlukan peninjauan, respons 409 menyatakan permintaan masuk antrean. Perubahan belum dijalankan.
2. Di menu profil → Pusat keamanan → Persetujuan, cocokkan organisasi, identitas pengaju, sasaran, tindakan dan rincian dengan permintaan resmi. Tolak jika bukti belum cukup. HR dengan lingkup organisasi penuh memeriksa organisasi sendiri. Super Admin memeriksa tindakan global, lintas organisasi atau akun Super Admin. Pengaju dan akun sasaran tidak dapat menjadi pemeriksa. Verifikasi ulang di UI dan pemeriksaan MFA maksimum lima menit di server tetap berlaku.
3. Setelah disetujui, pengaju mengulangi tindakan yang sama. Server mencocokkan versi, hak kedua pihak dan masa berlaku, lalu menggunakan persetujuan sekali. Perubahan pada data yang diikat membatalkan keputusan saat dicoba kembali. Perubahan yang sudah ditolak oleh validasi awal tidak diteruskan ke antrean.
4. Periksa riwayat di Pusat keamanan dan referensi di audit. Status permintaan, keputusan, pembatalan versi dan penggunaan berbagi ID permintaan persetujuan. ID permintaan HTTP membedakan setiap langkah.

## Keputusan implementasi dan batas

Antrean aktif di staging dan produksi serta development dengan MFA web aktif. Test menggunakan konfigurasi staging pada uji persetujuan. Tanpa MFA di development, alur lama tetap dapat digunakan. Masa berlaku lokal 15 menit sejak pengajuan. Panel menampilkan maksimum 50 entri yang belum kedaluwarsa. Sidik permintaan menggunakan HMAC dengan kunci server. Payload dan kata sandi tidak disimpan dalam antrean. Peran istimewa mencakup Super Admin, HR Admin, Office Admin dan BUJP Admin.

| Kelompok | Titik pemeriksaan |
|---|---|
| Kewenangan | Pembuatan admin, penggantian, penambahan dan pencabutan peran istimewa, status, email, penghapusan akun, reset kata sandi dan faktor kedua |
| Pemulihan | Kode pemulihan akun istimewa, pengaturan MFA berbantuan, pemulihan dan unduhan arsip database. Periksa kembali versi arsip sebelum penyerahan ke worker. |
| Periode dan pembayaran | Pengaju serta pemeriksa terakhir tidak boleh menyetujui edisi sendiri. Pembukaan periode, penguncian dan penerbitan edisi payroll, serta finalisasi tagihan melalui antrean. Pembuat tagihan tidak boleh menyetujui atau menolak tagihan sendiri. |
| Ekspor | Detail kehadiran dan rekap per karyawan, personel massal, unduhan laporan antrean berisi data pribadi, izin dan pembuatan ekspor foto. Data laporan langsung mengabaikan waktu pembuatan saat mencocokkan versi. |
| Konfigurasi | Flag aplikasi, profil penyimpanan, kebijakan foto dan kebijakan kehadiran aktif melalui jalur lama. Alur versi kebijakan mempertahankan pemeriksaan pengaju dan versi dampak yang sudah ada. |

Tidak ada pengecualian otomatis untuk akun tunggal. Siapkan pemeriksa independen sebelum aktivasi. Untuk kejadian darurat, catat insiden dan dampak, gunakan pemeriksa independen yang tersedia, batasi tindakan dan cocokkan audit setelah pemulihan. Bila tidak ada pemeriksa, tahan tindakan dan eskalasikan ke penanggung jawab insiden. Tidak ada jalur pintas melalui dashboard.

## Bukti dan pemulihan

Migrasi hingga 0096, downgrade ke 0095, upgrade ulang dan bootstrap lulus di PostGIS sementara. Tabel critical_approvals tidak diberikan ke peran pelaporan. Uji meliputi dua peran satu akun, organisasi berbeda, perubahan alasan, pencabutan peran aktif, pengajuan ulang, konsumsi satu kali dan pembuat tagihan. Uji operasi lainnya memakai konfigurasi regresi lokal. Belum ada UAT lengkap per jenis tindakan di staging bersama. Billing dan payroll tetap mengikuti batas aktivasi modul.

Jika terjadi kegagalan, hentikan tindakan kritis dan pertahankan audit. Pastikan tidak ada pekerjaan eksternal menunggu sebelum menurunkan versi. Downgrade 0096 menghapus antrean. Jangan mengaktifkan kembali keputusan lama. Konsumsi persetujuan dan penulisan ke Redis atau filesystem tidak atomik. Jika penulisan eksternal gagal, periksa keadaan aktual sebelum mengajukan ulang.

## Regresi gabungan 08 dan 09

Enam rangkaian backend lulus berturut-turut dengan 15, 31, 1, 21, 12 dan 4 eksekusi. Sebagian kasus diulang setelah perubahan. Peringatan terkait API lama FastAPI, asyncio dan SQLAlchemy masih ada. Rangkaian frontend terakhir lulus 209 uji, pemeriksaan tipe serta lint berkas yang diubah. [Audit 09](audit-sensitif.md).

Perintah terfokus dari root untuk mengulang pemeriksaan utama dengan data sintetis pada PostGIS sementara.

```sh
scripts/test-isolated.sh tests/test_independent_review.py tests/test_database_backups.py tests/test_editions.py tests/test_photo_exports.py tests/test_reports_api.py
scripts/test-isolated.sh tests/test_audit.py tests/test_audit_service.py tests/test_observability.py tests/test_retention_jobs.py tests/test_driver_retention.py
cd frontend
npm run typecheck
npm test
```
