# Gelombang ketujuh · Regresi web dan backend

1 Januari 2027 WIB · basis `0bab090` dengan perubahan lokal bersamaan. Pengujian berjalan di Mac tanpa ponsel dan tanpa publikasi.

## Hasil lokal

| Lingkup | Bukti |
|---|---|
| Frontend | `cd frontend && npm test -- --maxWorkers=2` lulus 304/304 tes dari 69 berkas dalam 73,64 detik dengan Node 26.15.1. |
| Pemeriksaan statis web | `npm run typecheck` lulus. `npm run lint` selesai tanpa galat, ada satu peringatan parameter `_reviewNow` yang tidak dipakai di [editor kebijakan](../../frontend/src/app/%28portal%29/attendance-policies/editor/page.tsx). |
| Isolasi konfigurasi | `bash scripts/mobile-regression.sh checks` lulus dua pemeriksaan konfigurasi staging sintetis dan tujuh tes alat UAT. Tujuh tes ini sudah termasuk dalam hitungan Python di bawah. |
| Python tanpa basis data | 58/58 lulus, mencakup identitas visual, UAT, izin pilot, metrik, evaluasi, rilis, penjadwalan beban, isolasi worker dan tanda terima sinkronisasi dengan sesi tiruan. |
| Penilaian kinerja perangkat | `python3 -m unittest discover -s mobile/tool -p test_performance.py` lulus 3/3 skenario pemeriksaan ambang dengan data sintetis. Pengukuran perangkat riil tetap terbuka. |

Putaran web pertama lulus 303 dari 304 tes. Kegagalan muncul kembali saat [tes pengamat timesheet](../../frontend/src/app/%28portal%29/driver/outsourcing.test.tsx) dijalankan sendiri. Fixture belum memuat `enabled_kinds` dari [API berkas](../../app/driver/files.py). Fixture kini mengaktifkan jenis `timesheet` agar tes benar-benar memeriksa dokumen terkunci dan ketiadaan tombol tindakan untuk pengamat. Izin dan kode aplikasi tetap sama.

## Mengulang pengujian Python tanpa basis data

Dari akar proyek, jalankan `bash scripts/mobile-regression.sh unit`. Mode [unit](../../scripts/mobile-regression.sh) memakai interpreter `.venv/bin/python` atau jalur dari `PYTHON`. Hasilnya 65 tes lulus, terdiri atas 58 tes backend, tiga tes alat kinerja dan empat tes negatif konfigurasi rilis Android. Tujuh tes UAT dari `checks` sudah tercakup dalam 58 tes tadi.

Saat memuat API, direktori sementara menghindari pemuatan .env. Tautan scripts dibutuhkan oleh tes CLI. Nilai acak sekali pakai disediakan untuk validasi konfigurasi saat impor. URL Postgres dan Redis diarahkan ke loopback port 1. Tidak ada pembuatan basis data, akses kunci penandatanganan atau rilis sungguhan di mode ini.

## Integrasi PostGIS

Regresi lengkap dijalankan dengan `bash scripts/test-isolated.sh --show-capture=no -rs`. Salinan kode dibuat saat proses dimulai pukul 00.41 WIB, sebelum perubahan sinkronisasi gelombang ini. Basis data PostGIS 16-3.5 di tmpfs memakai port loopback acak dan penanda khusus. Setiap fixture yang mereset skema harus memvalidasi penanda. Komponen Redis dan objek eksternal produksi tidak digunakan.

Hasil awal untuk 731 kasus adalah **724 lulus, 4 gagal, 3 dilewati** dengan 165 peringatan. Pytest melaporkan durasi 3.892,43 detik. **Keempat kegagalan lulus saat diuji ulang bersama** dalam satu proses yang memuat sembilan tes pada PostGIS baru sesudah koreksi. Hasil tersebut tidak dihitung dua kali. Suite lengkap belum diulang pada satu revisi akhir. Tidak ada klaim kesiapan rilis atau validasi biometrik dari hasil ini.

### Serah terima penugasan

[Kegagalan serah terima](../../tests/test_employment.py) direproduksi terpisah dengan HTTP 422 « Periksa tanggal dan jendela tugas lokasi tujuan. » Tanggal tugas fixture memakai UTC dan berbeda dari tanggal lokasi setelah tengah malam setempat. Fixture kini menghitung hari menurut zona kantor. Kasus ini juga menguji penolakan HTTP 422 saat pengganti belum memiliki penempatan, sukses HTTP 200 setelah penempatan utama diberikan dan penolakan pengulangan HTTP 409. Perubahan hanya di fixture dan asersi, tanpa pelonggaran validasi BKO.

Uji ulang `bash scripts/test-isolated.sh tests/test_employment.py::test_immediate_exit_handover tests/test_bko_candidates.py --show-capture=no` lulus 4/4 pada basis data sementara baru. Ruff untuk berkas ini bersih.

### Ekspor personel dan portal kebijakan

- [Ekspor personel](../../tests/test_personnel_export.py) sempat gagal HTTP 409 ketika fixture [laporan](../../tests/test_reports_api.py) membuat nama sintetis identik untuk dua karyawan. Kini tiap nama memiliki akhiran unik yang sama dengan akhiran nomor pegawai dan alamat surel. Pengujian identitas tetap memeriksa penolakan duplikat. Ketiga kelompok lulus 13 tes.
- [Portal kebijakan](../../tests/test_policy_portal.py) sempat mengharapkan status terjadwal untuk hari yang sudah dimulai di Jakarta. Kedua fixture kini menentukan hari esok dari zona organisasi. Kedua tes lulus.
- Ruff menemukan 24 temuan pada dua berkas fixture laporan dan kebijakan, turun dari 26 pada salinan awal. Sisa temuan mencakup urutan impor, sintaks, dan satu variabel lokal yang tidak dipakai.

```bash
bash scripts/test-isolated.sh tests/test_personnel_export.py tests/test_employee_identity.py::test_review_is_scoped_and_does_not_merge tests/test_reports_api.py --show-capture=no
bash scripts/test-isolated.sh tests/test_policy_portal.py --show-capture=no
```

### Monitor dan pemeriksaan ulang gabungan

[Probe PostGIS](../../tests/test_service_monitor.py) mengembalikan false di suite penuh, lalu lulus saat modul diuji sendiri. Probe memanggil pembuat sesi langsung sehingga semula melewati injeksi sesi dari fixture. Tes kini memakai mesin PostGIS sementara dan NullPool milik fixture untuk menghindari penggunaan ulang koneksi dari event loop lain. Pemeriksaan PostGIS tetap nyata. Asersi kegagalan dan pemulihan laporan, SOS dan database tetap berlaku. Ruff bersih untuk modul ini. Perbaikan lulus di pengujian gabungan berikut dengan hasil 9/9 dan 11 peringatan.

```bash
bash scripts/test-isolated.sh tests/test_employment.py::test_immediate_exit_handover \
  tests/test_personnel_export.py::test_personnel_export \
  tests/test_policy_portal.py::test_catalog_impact_simulation_and_draft_protection \
  tests/test_service_monitor.py --show-capture=no
```

### Skenario khusus di luar mode standar

- `bash scripts/test-isolated.sh --outage-drill` lulus 11/11 termasuk gangguan Redis dan PostGIS dengan dependensi sementara. Alamat probe dialihkan ke soket lokal tertutup tanpa menghentikan layanan lain.
- [Kapasitas](verification-38.md) memiliki laporan dan kriteria terpisah. Kelulusan regresi fungsional tidak membuktikan ambang P95 terpenuhi.
- [Pendaftaran dan login WebAuthn](../../tests/test_web_passkey_browser.py) · 1/1 lulus dalam 7,93 detik memakai autentikator virtual Chromium dan domain sintetis, tanpa kredensial nyata. Salinan skrip isolasi di memori menambahkan `RUN_PASSKEY_BROWSER=1` dan jalur cache Chromium lokal ke lingkungan uji kosong, menyalin hanya `frontend/src/lib/auth/passkeys.ts` dari sumber frontend dan menautkan dependensi node_modules yang sudah tersedia. Konfigurasi .env proyek tidak dimuat. Skrip isolasi asli tetap utuh.
