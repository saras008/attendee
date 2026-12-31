# 19 · Identitas dan riwayat pekerjaan

Evaluasi Codex pada salinan kerja 0bab090 dengan perubahan lokal dan migrasi 0098. Data sintetis, 31 Desember 2026. [Tiket](../issues/19-people.md) · [ADR 0032](../../../docs/adr/0032-periode-kerja-dan-akses.md) · [Urutan Fase 2](persiapan.md)

## Hasil pemeriksaan

Sebelumnya nomor induk tampak dapat diedit tetapi API mengabaikannya. Formulir perubahan status tidak mengirim status kerja. Daftar dapat menampilkan akun yang disamarkan sebagai belum terhubung. Tidak ada riwayat periode terpisah dan perubahan nama tidak memicu tinjauan.

- [Layanan karyawan](../../../app/services/employee_service.py) menjaga ID permanen dan menolak penggantian nomor induk melalui profil. Nomor dan email tetap diperiksa per organisasi. Dashboard mengirim versi updated_at untuk menolak penyimpanan profil usang. Pengguna API lama yang tidak mengirim versi belum mendapat perlindungan konflik tersebut.
- [Pemeriksaan nama](../../../app/services/employee_identity.py) berlaku saat membuat atau mengganti nama secara individual. Hanya kandidat dalam direktori yang dapat dibaca pada organisasi tujuan yang dipertimbangkan. Tinjau nama setelah normalisasi huruf, tanda baca, spasi dan urutan kata. Sebagai asumsi awal, nama alfabetis minimal sembilan karakter dengan selisih panjang paling banyak satu juga ditandai bila rasio kemiripan mencapai 90%. Uji ulang ketepatan dan biaya pemindaian pada skala organisasi pilot.
- Saat menerima 409 employee_identity_review, periksa nomor, riwayat dan identitas resmi lewat proses HR. Jika karyawan yang sama kembali, gunakan profil lama. Untuk orang berbeda, konfirmasi pengajuan terpisah. Konfirmasi merupakan pernyataan operator yang diaudit, tanpa penggabungan otomatis atau pengecualian aturan unik. Dua pengajuan individual bersamaan pada organisasi yang sama diperiksa bergantian.
- [Profil dashboard](<../../../frontend/src/app/(portal)/employees/[id]/page.tsx>) membedakan status profil, hubungan kerja, akun dan kesiapan. HR mendapat tab Riwayat kerja. API membatasi rincian pribadi pada HR sesuai lingkup atau karyawan sendiri. Super Admin tidak menerima kontak, ID akun, riwayat atau indikator privat. [Audit](../../../app/services/audit_service.py) menyaring kontak, gender dan tanggal lahir dari cuplikan profil karyawan ketika dicatat serta ketika dibaca lewat daftar audit. Riwayat lama tidak ditulis ulang.
- Draf, ditangguhkan dan diarsipkan memerlukan profil nonaktif. Berhenti memutus akses. Proses keluar belum berarti berhenti. Cuti tetap tersedia untuk kompatibilitas. Ketika kembali dari status berakhir, identitas tetap sama, periode bertambah dan akun tetap nonaktif. Perubahan berlaku saat disimpan. Penjadwalan masa depan serta peninjauan hak lama berada di tiket 26 dan 27.
- Kesiapan menunjukkan hambatan status kerja, lokasi utama aktif atau akun. Lolos pemeriksaan dasar menghasilkan status menunggu pemeriksaan, tanpa kewenangan baru. Pemeriksaan syarat lengkap mengikuti [26](../issues/26-join.md). Impor mencatat riwayat awal. Pratinjau nama serupa dan dukungan status baru pada impor mengikuti [21](../issues/21-import.md).

## Verifikasi dan pemulihan

[Migrasi](../../../migrations/versions/0098_employee_history.py) diuji naik, turun ke 0097, naik kembali dan bootstrap pada PostGIS sementara kosong. Data lama mendapat periode awal berdasarkan status saat migrasi. Waktu perubahan sebelum migrasi tidak direkonstruksi. Sebelum rollback pada data berisi riwayat, hentikan penulisan dan cadangkan riwayat. Skema lama tidak menerima status baru dan downgrade menghapus tabel riwayat. Jangan memaksa pemetaan ke aktif.

[Uji identitas](../../../tests/test_employee_identity.py) menyimulasikan akhir Maret dan awal April dengan jam pencatatan terkontrol, kegagalan audit sesudah perubahan, penolakan versi lama, akun yang tetap mati, dua organisasi dan dua transaksi bersamaan. [Uji antarmuka](<../../../frontend/src/app/(portal)/employees/[id]/page.test.tsx>) memeriksa tab dan nomor baca saja. [Uji perantara](../../../frontend/src/lib/api/employee-review.test.ts) memastikan kode tinjauan diteruskan tanpa rincian kontak.

Perintah pengulangan dari root hanya pada basis data baru sekali pakai.

```sh
scripts/test-isolated.sh tests/test_employee_identity.py tests/test_employees.py tests/test_accounts.py tests/test_imports.py tests/test_audit.py tests/test_audit_service.py
cd frontend
npm run typecheck
npm test
```

Hasil lokal mencakup 53 kasus backend berbeda yang lulus di beberapa putaran. Pada rangkaian 43 kasus, 40 lulus dan tiga uji akun terhenti karena memakai nama sintetis identik. Nama contoh dibuat berbeda sesuai nomor. Pemeriksaan cache akun massal juga diselaraskan dengan dua arahan private dan no-store yang dikirim server. Ketiga kasus lulus ulang bersama empat uji identitas. Sepuluh uji audit dan identitas lulus, termasuk satu pengulangan. Terdapat peringatan deprekasi dependensi. Frontend lulus 213 uji, TypeScript dan ESLint terfokus. UAT, migrasi data nyata dan aktivasi produksi belum dilakukan.
