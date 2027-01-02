# Amankan sesi dan data perangkat

Status: needs-triage

P0 · Fase 2 · Penanggung jawab usulan — Keamanan + Android

Prasyarat langsung — [28](28-audit.md)

## Tujuan dan kondisi awal

Ikuti butir 19–21 dalam [spesifikasi](../spec.md).

Ada penyimpanan dan sesi perangkat. Perilaku penguncian perlu diukur. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/core/storage](../../../mobile/lib/core/storage), [mobile/lib/core/device](../../../mobile/lib/core/device), [tests/test_device_sessions.py](../../../tests/test_device_sessions.py)

## Ruang lingkup dan kontrak

Amankan token, kunci aplikasi setelah 15 menit, lindungi layar sensitif, nilai integritas bertahap sesuai ADR 0008. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q19 — Terapkan Play Integrity bertahap sesuai ADR 0008. Izinkan opsi pengembang, tinjau indikasi root, evaluasi perangkat lama, tolak GPS palsu sesuai kebijakan. Setelah evaluasi, blokir operasi sensitif pada aplikasi terbukti dimodifikasi dan blokir emulator tanpa izin. Server memutuskan akses.
- Q20 — Login awal dengan kredensial dan verifikasi perangkat. Simpan token penyegaran dengan aman sesuai masa sesi server. Setelah 15 menit tidak aktif minta biometrik atau PIN perangkat. Autentikasi ulang tindakan sensitif. Cabut sesi perangkat hilang segera dan pertahankan antrean terenkripsi saat sesi berakhir.
- Q21 — Enkripsi data sensitif, samarkan pratinjau aplikasi dan batasi tangkapan layar biometrik serta identitas sensitif. Hindari token, koordinat dan data wajah di log. Ikuti ADR 0025 untuk arsip pribadi tanpa penyimpanan otomatis ke galeri.

## Uji dan kriteria penerimaan

- [ ] Uji sebelum dan sesudah ambang, refresh gagal, ganti akun, perangkat lama, pencabutan dan akses arsip Q21. Pastikan pratinjau aman.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Tanpa IMEI atau data wajah dalam log. Kembalikan mode observasi hanya untuk sinyal risiko tambahan.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil otomatis dan prosedur uji fisik](../verification-08.md) · [Progres](../progress.md). Verifikasi perangkat fisik dan layanan Google masih terbuka.

## Comments

Kontrak Q19 sebelum implementasi — Challenge menambah play_integrity_requested (default false), Signature menerima play_integrity_token opsional pada login, register dan activate. Klien lama tetap diterima. Server hanya mengamati hasil terikat tantangan tanpa mengubah izin, status kesalahan, skema basis data atau keputusan APK yang sudah ada. Tidak ada token observasi di arsip atau log.

Gelombang 10 · [Pengujian isolasi sesi dan rotasi](../security-wave10.md). Logout menutup penerus token pada keluarga yang sama. Akses dan refresh sesi yang memerlukan MFA memeriksa peran dan waktu verifikasi. Pemeriksaan fisik tetap terbuka.

[Gelombang 18](../db-wave18.md) · Kelayakan akun dan sesi terdaftar diperiksa bersama. Pemeriksaan ulang setelah penguncian tetap aktif.
