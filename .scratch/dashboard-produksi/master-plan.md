# Smart Attendance · Master plan produksi

[Prioritas produksi dan ketahanan](readiness/index.md) · Rilis ditahan. 45 dari 114 tiket selesai secara lokal, 69 tersisa.

[Fase 1](fase-1/penutupan.md) · 11 dari 14 tiket lulus lokal. Tiket 10, 14 dan 100 terbuka. [Fase 2](fase-2/penutupan.md) · 13 dari 14 lulus lokal. [Usulan matriks 03](fase-2/matriks-03.md) menunggu pemilik kewenangan. [Fase 3](fase-3/persiapan.md) · 10 dari 10 lulus lokal dalam [gelombang pertama](fase-3/gelombang-28-36.md) dan [gelombang kedua](fase-3/gelombang-31-37.md). Fase 4 · 9 dari 9 lulus lokal dalam [gelombang pertama](fase-4/matriks-38-41.md) dan [gelombang kedua](fase-4/operasional-42-46.md). Berikutnya [47](issues/47-dash.md). Pilot dan produksi ditahan.

[Pembagian agen](pembagian-agen.md) · [Antrean berdasarkan dependensi](antrean-agen.md)

[Fase 1 · biometrik 14](fase-1/biometrik.md) · 55 uji teknis lokal lulus. Aktivasi ditahan hingga laporan lapangan dan keputusan tertulis tersedia.

[Fase 1 · pembersihan 11](fase-1/pembersihan.md) · [Register privasi 12](fase-1/permintaan-privasi.md) · Uji sintetis lokal. Aktivasi menunggu keputusan retensi dan verifikasi pemulihan lengkap.

[Fase 1 · tiket 02 dan 88](fase-1/verifikasi.md) · 92 uji lokal lulus.

[Fase 1 · retensi 10](fase-1/retensi.md) · [Perangkat pilot 13](fase-1/perangkat-pilot.md) · Draf 19 kategori menunggu persetujuan privasi dan hukum. Jalur perangkat lulus simulasi lokal. Aktivasi produksi ditahan.

[Fase 1 · persetujuan independen 08](fase-1/persetujuan.md) · [Audit sensitif 09](fase-1/audit-sensitif.md) · Regresi lokal lulus. Keputusan retensi dan peninjauan staging masih terbuka.

[Fase 1 · inventaris RLS 05](fase-1/gelombang-rls.md) · [Pusat keamanan 07](fase-1/pusat-keamanan.md) · Pemeriksaan staging bersama dan UAT masih terbuka.

[Fase 1 · pilot RLS 04](fase-1/rls.md) · [Autentikasi dan sesi 06](fase-1/sesi.md) · Verifikasi lokal dengan data sintetis. Aktivasi pada lingkungan bersama masih ditahan.

[Audit Fase 0](audit-01/verifikasi.md) · Tiket 01 selesai untuk inventaris dan reproduksi. Dua temuan P0 lulus uji ulang lokal. Rilis tetap ditahan.

**Status saat ini — tahan peluncuran sampai bukti kelulusan tersedia.** Desain Q1–Q220 disepakati. Inventaris sumber dan backlog tersedia. Uji runtime, persetujuan UAT, kapasitas serta pemulihan versi calon rilis belum dibuktikan oleh pekerjaan perencanaan ini.

## Mulai di sini

1. Baca [aturan repository](../../AGENTS.md), [konteks arsitektur](../../docs/multi-model-vibe-coding-context.md), [glossary](../../GLOSSARY.md) dan [ADR terkait](../../docs/adr/).
2. Mulai dengan [01 · Validasi inventaris dan tiket lama](issues/01-audit.md). Tinjau [37 rute](feature-audit.md) dan reproduksi temuan lama memakai akun sintetis di lingkungan aman. Tandai yang sudah diperbaiki dengan bukti regresi.
3. Setelah 01, jalankan [02 · Isolasi akses](issues/02-scope.md) dan [88 · Isolasi lingkungan](issues/88-env.md) sebagai dua jalur awal. Proteksi aplikasi tetap berlaku selama pengujian RLS. Validasi perubahan status karyawan hingga pencabutan sesi dan kelayakan perangkat sebelum memasukkan pengguna pilot.
4. Buktikan satu transaksi lengkap dari jadwal terbit sampai rekap siap payroll untuk layanan pilot. Sertakan shift malam, izin, BKO, koreksi dan pemulihan setelah koneksi putus. Perluas hanya sesudah [keputusan rilis](production-checklist.md).

## Peta kerja

| Kebutuhan | Acuan |
|---|---|
| Menelusuri keputusan bisnis | [Spesifikasi sepuluh putaran](spec.md) |
| Memilih fase dan prioritas | [Roadmap dan matriks P0–P3](roadmap.md) |
| Memeriksa implementasi lama | [Audit fitur dan tiket lama](feature-audit.md) |
| Memilih pekerjaan berikutnya | [Pelacak 114 tiket](implementation-progress.md) dan [dependensi](dependency-map.md) |
| Membuktikan keputusan tercakup | [Pemetaan Q1–Q220 dan kriteria penerimaan](acceptance-criteria.md) |
| Merencanakan uji | [Strategi pengujian dan UAT](testing-strategy.md) |
| Menyetujui atau menahan rilis | [Checklist produksi](production-checklist.md) |

## Aturan kerja

Gunakan satu tiket per tujuan. Periksa kembali kode karena inventaris ini dapat tertinggal. Pecah perluasan lintas modul bila audit menemukan beberapa perubahan yang dapat dirilis mandiri. Tautkan tiket lama dan bukti regresi.

Ikuti [lima label repository](../../docs/agents/triage-labels.md). Gunakan needs-triage untuk penilaian awal, needs-info untuk keputusan yang belum tersedia, ready-for-agent untuk pekerjaan terdefinisi, ready-for-human untuk verifikasi atau otorisasi manusia dan wontfix untuk keputusan tidak dikerjakan dengan alasan. Periksa prasyarat sebelum mulai meski tiket siap secara spesifikasi. Catat implementasi, bukti uji dan persetujuan rilis secara terpisah. Tambahkan riwayat di bagian Comments tiket.

P0 berlaku pada lingkup yang diaktifkan. Masalah isolasi bersama menghentikan semua modul terdampak. Perhitungan Billing yang belum layak menahan penagihan resmi. Pilot kehadiran mandiri dapat dinilai terpisah bila Billing benar-benar terisolasi. Persetujuan rencana tidak memberikan izin deployment, pembayaran, distribusi dokumen atau perpindahan organisasi.
