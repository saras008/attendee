# Panduan implementasi mobile

**Tahap saat ini — [audit statis 28](baseline.md) selesai.** Lihat [inventaris teknis](baseline-inventory.md) dan [hasil per tiket](progress.md). [Tiket 25](verification-25.md) terverifikasi lokal. Tiket 08 dan 29 masih terbuka.

| Kebutuhan | Dokumen |
|---|---|
| Memahami keputusan yang disetujui | [Spesifikasi Q1–Q81](spec.md) |
| Menentukan fase dan prioritas | [Roadmap](roadmap.md) |
| Memilih tiket dan melihat dampak perubahan | [Dependensi dan indeks 39 tiket](dependency-map.md) |
| Mengukur kelulusan | [Kriteria penerimaan](acceptance-criteria.md) dan [matriks uji](test-matrix.md) |
| Menangani gangguan | [Register risiko](risk-register.md) |
| Mengizinkan atau menunda rilis | [Checklist produksi](production-checklist.md) |
| Menjalankan uji lapangan | [Rencana pilot](pilot-plan.md) |
| Mencatat bukti | [Progres](progress.md) |

## Cara mengerjakan satu tiket

1. Baca [AGENTS](../../AGENTS.md), [konteks](../../docs/multi-model-vibe-coding-context.md), [glosarium](../../GLOSSARY.md), ADR relevan dan aturan direktori. Cocokkan kondisi awal dengan revisi aktual dan perubahan lokal.
2. Periksa hasil prasyarat. Status triage mengikuti [lima label](../../docs/agents/triage-labels.md). Catat pekerjaan selesai di progres. Gunakan needs-info untuk keputusan yang belum tersedia, ready-for-agent untuk lingkup mandiri yang sudah jelas dan ready-for-human untuk tugas manusia.
3. Baca implementasi dan tes terdekat. Rekam perbedaan dari spesifikasi. Untuk perubahan perilaku, tulis tes yang memperlihatkan kesenjangan dahulu. Kerjakan satu alur yang dapat diuji sampai selesai.
4. Periksa otorisasi server per organisasi, lokasi, penugasan dan operasi. Uji kasus diizinkan dan ditolak. Jangan mengandalkan penyembunyian menu. RLS pada ADR 0036 belum boleh diasumsikan aktif.
5. Jalankan uji terfokus lalu regresi lintas klien yang terdampak. Gunakan [matriks](test-matrix.md). Rekam bukti dan hasil pemulihan sebelum membuka pekerjaan yang bergantung padanya.

## Kontrak dan migrasi

- Inventarisasi metode, rute /api/v1, skema respons, aturan peran, status kegagalan, versi klien terlama dan kebijakan retry. Rute baru dalam tiket adalah usulan hingga skema aktual diperiksa.
- Untuk pengiriman ulang, gunakan ID stabil dan verifikasi pemilik, lingkup serta isi. Pisahkan kesalahan sementara, sesi kedaluwarsa, konflik dan penolakan final. Jangan mengulang penolakan final tanpa tindakan.
- Tambahkan migrasi Alembic bila skema berubah. Uji database baru dan peningkatan dari skema sebelumnya dengan data sintetis. Tambah kolom kompatibel terlebih dahulu, isi bertahap, validasi hitungan dan batas organisasi, lalu aktifkan pembaca baru. Tunda penghapusan sampai semua versi yang bergantung sudah dipensiunkan.
- Rilis API kompatibel dahulu lalu aplikasi. Bila regresi muncul, tahan distribusi, matikan fitur terkait melalui kontrol berizin dan pulihkan artefak kompatibel. Jaga pembaca antrean lama. Pemulihan database hanya melalui prosedur ADR 0028.
- Jangan salin .env, rahasia atau bukti petugas ke tiket. Jangan gunakan database operasional untuk fixture, latihan rollback atau beban.

## Batas keputusan

Q1–81 adalah keputusan produk. Penomoran tambahan, pemilik per tiket, urutan dependensi dan rincian pengukuran adalah rancangan pelaksanaan yang dapat disesuaikan berdasarkan audit. Persetujuan desain tidak mengaktifkan kredensial, publikasi aplikasi atau deployment.
