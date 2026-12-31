# Fase 2 · Master data dan akses

**[19](identitas.md), [20](akun.md), [22](penempatan.md), [25–27](siklus-akses.md), [18, 21, 23](struktur-impor-kompetensi.md) dan [24, 15–17](ruang-kerja.md) lulus lokal (13 dari 14 tiket).** [03](../issues/03-roles.md) menunggu pengesahan matriks kewenangan sebelum penutupan fase. Pilot dan produksi ditahan.

## Urutan 14 tiket

| Urutan | Prasyarat langsung | Sasaran verifikasi |
|---|---|---|
| A · [19](../issues/19-people.md) | 02 | Pisahkan identitas, status kerja, akun, dan kesiapan. Nomor induk unik dalam organisasi. Nama mirip memicu tinjauan tanpa penggabungan. |
| A · [15](../issues/15-nav.md), [18](../issues/18-org.md) | 02 | Uji URL lama, fokus keyboard, menu per izin, siklus atasan dan promosi tanpa kenaikan hak. |
| A · [24](../issues/24-delegate.md) | 02, 09 | Uji batas waktu persis, sesi aktif, audit, larangan pelimpahan berantai dan persetujuan sendiri. |
| A · [03](../issues/03-roles.md) | 02 | Pemilik kewenangan menyepakati matriks sebelum implementasi profil. Tidak ada pemberian hak otomatis. |
| B · [20](../issues/20-account.md), [22](../issues/22-placement.md) | 19 dan 06 untuk 20, hanya 19 untuk 22 | Samakan validasi tunggal dan massal. Mutasi 1 April menjaga Maret dan satu penempatan utama. Ulangi galat 503 pada pemilih karyawan. |
| B · [21](../issues/21-import.md), [23](../issues/23-skill.md) | 19 | Ulangi hanya baris gagal. Tolak tugas dengan SIM wajib kedaluwarsa tanpa membuka nomor dokumen. |
| B · [16](../issues/16-table.md) | 15 | Lokasi saat 503 menampilkan galat dan coba lagi. Hasil kosong yang sah tetap berbeda. Uji konflik simpan. |
| C · [25](../issues/25-access.md), [26](../issues/26-join.md), [27](../issues/27-exit.md) | 20 dan 22 untuk ketiganya, tambahan 13 untuk 26, 09 untuk 27 | Uji akses lokasi lama, masuk kembali tanpa mengembalikan peran lama dan pemutusan akses tepat waktu walau pengalihan tugas gagal. |
| C · [17](../issues/17-prefs.md) | 16 | Cabut preferensi lokasi saat izin berubah tanpa menyembunyikan alarm kritis. |

Urutan A–C menunjukkan kelompok yang bisa berjalan sejajar sesuai prasyarat masing-masing. Keputusan profil 03 tidak menghambat 19. [Temuan patroli 56](../issues/56-patrol.md) tetap berada di fase layanan. [Perbaikan P0 terdahulu](../audit-01/verifikasi.md) dilengkapi oleh [verifikasi 27](siklus-akses.md).

## Paket awal tiket 19

Tujuh regresi awal lulus pada PostGIS sintetis, salinan kerja 0bab090, 31 Desember 2026. [Direktori](../../../tests/test_employees.py) mencakup nomor duplikat, lintas organisasi, pembatasan kontak Super Admin, HR satu organisasi, penolakan klien dan pencabutan sesi saat berhenti. [Izin](../../../tests/test_phase6_api.py) mencakup derivasi lingkup. Hasil ini belum membuktikan alur nama mirip, status terpisah, atau kesetaraan validasi akun.

```sh
scripts/test-isolated.sh tests/test_employees.py::test_duplicate_employee_number tests/test_employees.py::test_cross_organization_employee_access_denied tests/test_employees.py::test_super_admin_roster_hides_private_employee_fields tests/test_employees.py::test_hr_can_read_private_employee_fields_in_own_organization tests/test_employees.py::test_client_viewer_cannot_read_employee_directory_or_profiles tests/test_employees.py::test_termination_revokes_all_sessions_and_requires_explicit_reactivation tests/test_phase6_api.py::test_phase6_permissions_are_scope_derived
```

1. Petakan status yang digunakan [layanan karyawan](../../../app/services/employee_service.py) dan konsumen akun, sesi, filter serta profil. Dokumentasikan pemetaan data lama sebelum menambah migrasi.
2. Buat dua organisasi sintetis dengan nomor sama dan dua karyawan bernama mirip dalam satu organisasi. Uji pembuatan dan perubahan lewat API termasuk dua permintaan bersamaan. Pastikan tidak ada saran dari organisasi lain.
3. Uji profil sendiri, HR, Super Admin dan klien melalui UI dan API langsung. Periksa respons, audit dan galat tanpa menyalin kontak pribadi. Perubahan status kerja tidak boleh memulihkan akses lama.
4. Uji kegagalan sebagian, pengulangan dan pemulihan. Catat hasil pada tiket sebelum melanjutkan konsumen identitas 20–23.

## Keputusan yang diminta untuk 03

[Usulan v1 dan lembar keputusan](matriks-03.md) · [Evaluasi penutupan](penutupan.md) · [Persiapan Fase 3](../fase-3/persiapan.md)

Untuk Direktur, Finance, Manajer Operasional dan Koordinator Wilayah, catat per modul organisasi dan lokasi yang diizinkan, akses agregat atau detail, tambah, ubah, nonaktifkan, setujui, terbitkan, ekspor, data sensitif dan pengelolaan akses. Catat pemeriksa dan versi keputusan. Uji pratinjau sebelum dan sesudah, gabungan peran, serta penolakan unduh langsung ketika hanya agregat yang diizinkan. Jangan menyimpulkan hak dari jabatan.
