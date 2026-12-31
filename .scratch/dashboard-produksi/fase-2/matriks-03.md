# Tiket 03 · Usulan matriks kewenangan v1

**Belum disahkan. Tidak berlaku untuk pemberian akses.** Pada 31 Desember 2026 pengguna memilih menyimpan usulan untuk pemilik kewenangan. Penyusun teknis Codex. Tidak ada perubahan peran, sesi, konfigurasi, skema atau data pengguna. [Tiket 03](../issues/03-roles.md) · [Spesifikasi Q66–68](../spec.md) · [Matriks per tindakan dalam CSV](matriks-03-v1.csv)

## Keputusan yang diminta

Apakah pemilik kewenangan menyetujui empat profil hanya-baca berikut beserta larangan dan batas gabungannya untuk implementasi lokal? Catat setiap perubahan sebagai versi baru. Persetujuan rancangan tidak memberikan peran kepada akun atau menyetujui rilis.

| Profil usulan | Unit yang dapat dilihat | Kehadiran | Cakupan personel | Batas eksplisit |
|---|---|---|---|---|
| Direktur | Satu organisasi yang diberikan | Total | Total kebutuhan dan pengisian | Tanpa rincian lokasi atau orang |
| Finance | Satu organisasi yang diberikan | Total untuk rekonsiliasi | Ditolak | Tanpa nominal, slip, kontrak, margin atau identitas |
| Manajer Operasional | Per lokasi aktif dalam organisasi yang diberikan | Agregat per lokasi | Kebutuhan, pengisian dan kekurangan per lokasi | Tanpa organisasi lain, keputusan atau pengaturan jadwal |
| Koordinator Wilayah | Hanya lokasi aktif yang ditunjuk secara eksplisit dalam organisasi yang diberikan | Agregat per lokasi | Kebutuhan, pengisian dan kekurangan per lokasi | Tidak mewarisi lokasi baru dari nama wilayah, jabatan, penempatan atau atasan |

Kehadiran dihitung per penugasan pada tanggal bertugas setelah aturan [28](../issues/28-attendance.md) tervalidasi. Unit tampilan perlu membedakan jumlah penugasan dengan jumlah orang unik. Cakupan membandingkan kebutuhan dan penugasan terisi pada periode yang sama. Jangan mengubah data belum tersedia menjadi nol. Pemilik data perlu menetapkan cara menyamarkan kelompok kecil sebelum aktivasi agar agregat tidak mengungkap satu orang.

## Pembatasan bersama

- Tolak semua modul dan tindakan di luar sel yang diizinkan. Ini mencakup rincian individu, daftar nama, kontak, GPS, foto, biometrik, data sensitif, penggajian, billing, laporan mentah, audit, administrasi dan pelimpahan. Tolak tambah, ubah, nonaktifkan, setujui, terbitkan, ekspor dan kelola akses.
- Autentikasi web mengikuti [ADR 0024](../../../docs/adr/0024-autentikasi-dua-faktor-web.md). Periksa identitas aktif, otorisasi terkini dan lingkup di server pada setiap permintaan. Jangan mengirim rincian ke peramban untuk dijumlahkan di sana. Tolak akses langsung ke ekspor, pembuatan pekerjaan, hasil, tautan berkas dan unduh ulang.
- Ikat setiap tindakan dengan sumber peran, organisasi dan lokasi pada pemberian yang sama. Penjumlahan peran tidak boleh memasangkan hak dari organisasi A dengan lokasi B. Lingkup kosong untuk Koordinator berarti tidak ada akses. Periksa ulang setelah lokasi dinonaktifkan atau peran dicabut.
- Sebelum menyimpan, tampilkan kewenangan lama dan baru, sumber peran per tindakan, identitas organisasi dan lokasi, konflik serta alasan. Contoh konflik penting adalah profil baru bersama Supervisor lama yang sudah dapat mengekspor. Usulan ini tidak mencabut hak lama diam-diam. Tahan kombinasi tersebut untuk keputusan pemilik dan jangan menawarkan aktivasi otomatis. Pertahankan sepuluh peran dan jalur pemeriksaan independen yang ada.
- Catat pengaju, pemeriksa, versi, lingkup, alasan dan perubahan tanpa bukti sensitif. Cabut akses dan batalkan sesi terdampak ketika hak berubah. Untuk pemulihan, hentikan pemberian baru, bandingkan audit dengan pemberian terakhir yang sah dan uji ulang URL langsung.

## Pratinjau sintetis

| Tahap | Total kehadiran organisasi A | Cakupan A1 | Cakupan A2 dan B1 | Ekspor |
|---|---|---|---|---|
| Awal | Finance | Ditolak | Ditolak | Ditolak |
| Tambah Koordinator Wilayah A1 | Finance | Koordinator Wilayah | Ditolak | Ditolak |
| Cabut Koordinator Wilayah A1 | Finance | Ditolak | Ditolak | Ditolak |

Jalankan `python3 .scratch/dashboard-produksi/fase-2/simulasi_03.py` dari akar proyek. [Simulasi](simulasi_03.py) membaca CSV dan memeriksa delapan kombinasi profil dan modul, sembilan larangan per baris, MFA, beda organisasi, lingkup kosong serta perubahan di atas. Simulasi tidak memanggil API dan tidak membuktikan keamanan sesi atau pengunduhan nyata.

## Bukti awal dan syarat pembukaan kembali

Pada salinan kerja 0bab090, [RoleGrant](../../../app/schemas/account.py) menerima sepuluh nama yang ada. Percobaan validasi lokal untuk director, finance, operations_manager dan regional_coordinator ditolak. Enam uji PostGIS sementara lulus untuk [isolasi dashboard](../../../tests/test_dashboard_isolation.py), penggantian beberapa peran dan sumber izin dalam [API](../../../tests/test_phase6_api.py), serta penegakan lingkup [laporan](../../../tests/test_reports_api.py). Uji ini hanya mencakup peran lama.

Sesudah pengesahan, perluas validasi akun, autentikasi web, pemeriksaan server dan [pratinjau akun](../../../frontend/src/components/settings/account-role-dialog.tsx) secara konsisten. Uji keempat profil melalui API dan UI dengan sesi aktif, dua organisasi, dua peran, permintaan unduh langsung, audit, pencabutan dan pemulihan. Jangan menutup tiket berdasarkan simulasi saja.

| Catatan pengesahan | Isian pemilik kewenangan |
|---|---|
| Versi yang ditinjau | v1 usulan |
| Pemilik, jabatan dan mandat organisasi | Belum diisi |
| Pemeriksa operasional, Finance dan keamanan | Belum diisi |
| Keputusan per profil dan pengecualian | Menunggu |
| Kelompok kecil dan konflik dengan hak lama | Menunggu |
| Tanggal, referensi keputusan dan bukti tersamarkan | Belum tersedia |
