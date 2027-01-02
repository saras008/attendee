# Jalankan regresi kritis dan UAT staging

Status: ready-for-human

P0 · Fase 7 · Penanggung jawab usulan — QA + HR

Prasyarat langsung — [24](24-beban.md), [26](26-pemulihan.md), [36](36-peran.md), [37](37-rollback.md), [20](20-akses.md)

## Tujuan dan kondisi awal

Tes terpisah belum membuktikan alur lintas perangkat. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/test](../../../mobile/test), [tests](../../../tests)

## Ruang lingkup dan kontrak

Jalankan matriks kritis, peran dan UAT 14 peserta pada kandidat staging yang sama. Catat waktu, bantuan dan hasil. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q69 — Uji Android lama RAM 2–3 GB, entry-level 3 GB, menengah 4–6 GB, tinggi 8 GB ke atas dan pembatas baterai agresif pada perangkat fisik yang mewakili pengguna. Konfirmasi dukungan Android 7 lewat pengujian.
- Q70 — Wajib lulus 20 skenario kritis dan alur tiap peran pada [matriks uji](../test-matrix.md).
- Q71 — Otomatiskan analisis, tes Flutter, backend, web, integrasi, kontrak, migrasi, keamanan dan pengukuran performa sesuai perubahan. Gunakan data sintetis dan database sekali pakai untuk fixture destruktif.
- Q72 — UAT staging melibatkan 3 Security, 3 Cleaning, 2 Driver, 2 Staff, 2 Supervisor dan 2 HR/Admin. Seluruh tugas kritis berhasil, ≥95% tugas rutin mandiri dan tanpa kendala penghalang pekerjaan utama.

## Uji dan kriteria penerimaan

- [ ] Semua skenario kritis lulus, ≥95% tugas rutin mandiri dan tidak ada penghalang tugas inti. Ulangi kasus gagal setelah perbaikan.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Gunakan identitas sintetis dan bukti tersanitasi. Tolak kandidat bila hasil tidak lengkap.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak lokal sebelum perubahan · Regresi otomatis dipisahkan dari hasil manusia. Bekukan daftar tugas sebelum UAT. Ikat hasil tiap percobaan ke sidik kandidat staging. Catat durasi, bantuan, kegagalan, penghalang dan bukti tersanitasi. Hitung pengulangan terpisah. Tolak data tidak lengkap, kandidat campuran dan bukti yang tidak memenuhi Q69–72. Tanpa perubahan API.

[Regresi lokal dan batas bukti](../verification-33.md) · [Pelaksanaan UAT](../uat-33.md).

Gelombang 8 · [Hasil integrasi dan kesiapan staging](../integration-wave8.md) mencakup bootstrap Super Admin, 2FA virtual, pemeriksaan asal browser, konfigurasi dan regresi lintas lapisan. Kandidat resmi dan UAT lapangan tetap terbuka.

Gelombang 9 · [Paket pengujian](../release-wave9.md) mengikat lembar QA dan UAT kosong ke satu kandidat. Paket simulasi wajib ditolak evaluator. Jangan menandai distribusi, UAT atau perangkat lulus dari simulasi ini.

Gelombang 10 · [Pemeriksaan kontrak sebelum build dan pembuatan kit](../features-wave10.md) lulus lokal. Kandidat staging resmi dan UAT 14 peserta belum tersedia.

[Gelombang 15](../regression-wave15.md) · Regresi API peran dan pengisian 63 tugas di Chromium. UAT 14 peserta belum berlangsung.

[Gelombang 17](../handoff-wave17.md) · Paket latihan 63 tugas dan 27 skenario perangkat diverifikasi tanpa jaringan. UAT manusia memerlukan kandidat resmi.
