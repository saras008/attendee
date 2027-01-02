# 68 · Penutupan dasar kehadiran

Basis lokal 86b6f0a beserta perubahan Fase 7. Tiket 68 berasal dari Fase 8 dan didahulukan untuk verifikasi Driver. Agen periode memeriksa data sintetis. Aktivasi, persetujuan pemilik proses dan uji staging masih terbuka.

## Penggunaan

Di Laporan → Rekap pilih satu lokasi dan rentang dokumen, lalu buka Penutupan dasar kehadiran. Pilihan lokasi menentukan organisasi dan daftar kontrak yang dapat dipilih. Payroll mencakup semua lokasi organisasi. Billing mencakup satu kontrak. Rekap operasional dan lampiran berfoto tetap mengikuti edisi lokasi dan ADR 0026. Draf payroll lokasi lama tetap dihormati oleh pemeriksaan koreksi.

[API periode](../../../app/phase6/period_closing.py) membatasi pengelolaan pada Super Admin atau HR organisasi. Dari periode terbuka, periksa selisih, ajukan, setujui dan kunci. Bukti persetujuan batal dipakai untuk mengunci bila sumber atau hak penyetuju berubah. Kembalikan untuk rekonsiliasi bila diperlukan. Tenggat dicatat dan ditampilkan per periode tanpa menutup otomatis. Pengaju atau pembuat tidak dapat menyetujui sendiri. Kunci dan buka kembali memerlukan pula pemeriksaan Pusat keamanan di lingkungan yang memberlakukan tiket 08. Setiap transisi memerlukan alasan dan dampak.

[Penguncian](../../../app/phase6/periods.py) mempertahankan dasar kehadiran sampai revisi disetujui orang lain. Revisi mengarsipkan versi lama dan membuka versi berikutnya dalam satu transaksi. Kunci payroll menghalangi koreksi selama periode terkait. Kunci billing melindungi dasar penagihan tersimpan dan menahan persetujuan tagihan lama yang bertumpang tindih. Perubahan sumber setelah pembukaan payroll tidak menghitung ulang billing terkunci. Gunakan revisi billing tersendiri jika perlu. Tidak ada jalur unduh baru.

## Verifikasi lokal

- [Regresi periode](../../../tests/test_period_closing.py) memakai PostGIS 16 sekali pakai melalui scripts/test-isolated.sh. Kehadiran Driver 26 Januari dan 1 Februari masing-masing 465 menit. Setelah hubungan lokasi saat ini dilepas, billing Januari tetap 465 menit dan payroll 21 Januari hingga 20 Februari tetap 930 menit untuk satu orang. Revisi payroll menghasilkan R2 terbuka, R1 tetap dapat ditelusuri dan billing tetap terkunci. Periode tumpang tindih dengan jenis dan lingkup sama ditolak. Pengajuan sendiri, versi usang dan akses administrator lokasi ditolak.
- [Panel](<../../../frontend/src/app/(portal)/reports/period-closing.tsx>) dan [uji UI](<../../../frontend/src/app/(portal)/reports/period-closing.test.tsx>) memeriksa pengiriman kontrak, tenggat, konfirmasi keputusan dan versi. Sebanyak 19 pengujian Vitest laporan, TypeScript dan ESLint terkait lulus.

- [Regresi edisi](../../../tests/test_editions.py) mencakup penghambat BKO dan lembur, revisi setelah ekspor, pemeriksaan izin unduh dan penolakan setelah pencabutan lingkup. Seluruh tiga pengujian edisi lulus.

### Prasyarat 67

Lima tes backend lulus di basis terisolasi, termasuk [dua shift dan BKO](../../../tests/test_reports_api.py) yang mencatat satu orang dengan dua penugasan. Uji periode diperluas dan lulus ulang secara terpisah. Rekap HR dengan filter lokasi historis tetap menunjukkan catatan hari yang dipilih setelah hubungan lokasi saat ini dihapus. Pemakaian kembali filter dengan lokasi luar organisasi ditolak. Perubahan menit terlambat setelah persetujuan menahan penguncian. Pengujian ini belum mengesahkan seluruh tiket 67. Penyebut kewajiban pada rekap umum masih perlu diuji untuk perubahan status dan mutasi lintas lokasi karena sebagian kueri menggunakan EmployeeOffice saat ini.

## Batas dan pemulihan

Sumber yang ditutup adalah catatan kehadiran, menit kerja dan lembur disetujui. Belum ada perhitungan uang atau transfer bank. Driver memakai referensi kontrak pada saat absen. Untuk layanan lain sistem memakai tautan roster dan menahan penguncian bila ada kontrak sejenis yang tumpang tindih. Selisih lokasi yang tidak memiliki referensi catatan dapat menahan seluruh kontrak di lokasi sebagai langkah konservatif. Tinjau beban rekonsiliasi lintas lokasi dengan volume staging sebelum aktivasi.

Terapkan [migrasi 0124](../../../migrations/versions/0124_period.py) serta izin API sebelum menjalankan versi ini. Jika menyimpang hentikan finalisasi dan unduhan terkait, pertahankan kunci, audit serta arsip, lalu pulihkan versi kompatibel dari salinan yang diuji. Downgrade menolak membuang riwayat. Jangan kembali ke aplikasi yang mengabaikan kunci baru.
