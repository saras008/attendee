# Bukti pengujian lokal · 31 Desember 2026

**Arsip pengujian awal.** Lihat [hasil terbaru dan perbaikan P0](verifikasi.md).

[Ringkasan](hasil.md) · [Rute](rute.md)

| Pemeriksaan | Hasil |
|---|---|
| npm run build | Berhasil pada salinan bersih dari berkas lingkungan. Next.js 16.4.6 menghasilkan 43/43 keluaran statis termasuk rute tambahan. |
| npm run typecheck dan npm run lint | Lulus. Satu peringatan _reviewNow tidak dipakai di attendance-policies/editor/page.tsx sekitar baris 90. |
| npm test di frontend | 202/203 lulus dari 45 berkas. Satu ekspor PDF Driver gagal. |
| Playwright dengan snapshot asli | 19/23 lulus. Dua perbedaan visual dan dua timeout Rekap. |
| flutter test --no-pub | 165/165 lulus. Dipakai untuk regresi lintas aplikasi. |
| Diagnosis API tambahan | 2/4 lulus. test_tomorrow dan test_editor_profile lulus. test_future_contract dan test_termination gagal sesuai laporan P0. |

## Diagnosis pengujian antarmuka

- driver/reports/page.test.tsx mengharapkan unduhan PDF tetapi apiDownload tidak terpanggil. Untuk data klien, halaman menjalankan stepUp(true). Tiruan API tidak menyediakan post untuk dua tahap verifikasi. Dalam salinan terpisah, tiga kasus lulus dengan tiruan keberhasilan, penolakan dan hak baca. Pertahankan verifikasi pada aplikasi.
- reports.spec.ts memberi respons daftar umum untuk opsi foto. photo-export.tsx membaca opts.contracts.map pada nilai yang tidak tersedia. Setelah menyediakan objek opsi dengan contracts kosong, manage dan final false, serta daftar foto kosong dalam salinan sementara, 4/4 kasus laporan lulus. Tambahkan uji respons tidak valid.
- Perbedaan visual desktop berulang pada area logo, dalam rentang x 20–55 dan y 14–49. Periksa aset dan lingkungan render sebelum menerima perubahan acuan. Snapshot asli tetap dipertahankan.

Hasil diagnosis tidak menggantikan hasil awal. Uji Playwright memakai server lokal dengan fixture. Matriks integrasi terpisah memakai build standalone, 1440 × 900 untuk API lokal dan 1280 × 844 atau 360 × 844 untuk simulasi. Selama simulasi respons modul ditunda 650 ms. Tampilan diamati setelah navigasi, tanpa mengukur lama indikator muat.

| Berkas E2E | Kasus | Hasil |
|---|---|---|
| attendance-policies.spec.ts | policy list and editor fit 360 | Lulus |
| attendance-policies.spec.ts | policy list and editor fit 1440 | Lulus |
| dashboard-mobile.spec.ts | ringkasan fits the viewport and supports keyboard at 360px | Lulus |
| dashboard-mobile.spec.ts | ringkasan fits the viewport and supports keyboard at 430px | Lulus |
| dashboard-mobile.spec.ts | ringkasan fits the viewport and supports keyboard at 1440px | Lulus |
| dashboard.visual.spec.ts | office dashboard desktop visual regression | Gagal |
| dashboard.visual.spec.ts | office dashboard mobile visual regression | Lulus |
| dashboard.visual.spec.ts | super admin dashboard desktop visual regression | Gagal |
| driver.spec.ts | Driver registry and settings fit 390 | Lulus |
| driver.spec.ts | Driver registry and settings fit 1366 | Lulus |
| driver.spec.ts | Driver-only client reaches a restricted report from the portal | Lulus |
| driver.spec.ts | HR assigns a reserve driver to one client and its locations | Lulus |
| driver.spec.ts | PIC must explain overtime returns and use the current revision | Lulus |
| driver.spec.ts | HR uses shared placement, employee and report navigation for Driver | Lulus |
| login.spec.ts | redirects unauthenticated visitors to the sign-in page | Lulus |
| login.spec.ts | validates credentials before calling the backend | Lulus |
| login.spec.ts | uses the verified login session without fetching it again after OTP | Lulus |
| photo-backups.spec.ts | Backup Foto 1440 | Lulus |
| photo-backups.spec.ts | Backup Foto 390 | Lulus |
| reports.spec.ts | Laporan Monitoring 1440 | Lulus |
| reports.spec.ts | Laporan Monitoring 390 | Lulus |
| reports.spec.ts | Rekap interaktif 1440 | Gagal |
| reports.spec.ts | Rekap interaktif 390 | Gagal |

## Pytest terpilih

233 lulus, 0 gagal, 0 dilewati. Tiga kelompok pengujian pada PostGIS sementara terpisah. Empat diagnosis tambahan di atas dihitung terpisah. Jalankan hanya pada basis data uji sekali pakai tanpa konfigurasi atau kredensial pengembangan. Uji pekerjaan cadangan memakai simulasi.

| Modul atau kelas | Lulus | Gagal | Dilewati |
|---|---|---|---|
| tests.test_accounts | 10 | 0 | 0 |
| tests.test_announcements_api | 8 | 0 | 0 |
| tests.test_attendance_api | 18 | 0 | 0 |
| tests.test_auth_placement | 1 | 0 | 0 |
| tests.test_cleaning_area_assignments_api | 9 | 0 | 0 |
| tests.test_client_portal | 3 | 0 | 0 |
| tests.test_dashboard_summary_round1 | 3 | 0 | 0 |
| tests.test_dashboard_summary_round2 | 5 | 0 | 0 |
| tests.test_dashboard_summary_round3 | 4 | 0 | 0 |
| tests.test_dashboard_summary_round7 | 5 | 0 | 0 |
| tests.test_database_backups | 4 | 0 | 0 |
| tests.test_driver_api | 5 | 0 | 0 |
| tests.test_driver_outsourcing | 5 | 0 | 0 |
| tests.test_driver_placements | 3 | 0 | 0 |
| tests.test_driver_registry | 4 | 0 | 0 |
| tests.test_driver_reports | 1 | 0 | 0 |
| tests.test_employees | 16 | 0 | 0 |
| tests.test_guard_notifications | 2 | 0 | 0 |
| tests.test_guard_routes | 14 | 0 | 0 |
| tests.test_health | 1 | 0 | 0 |
| tests.test_leave_api | 12 | 0 | 0 |
| tests.test_offices | 8 | 0 | 0 |
| tests.test_organizations | 8 | 0 | 0 |
| tests.test_phase6_api | 7 | 0 | 0 |
| tests.test_photo_backups | 3 | 0 | 0 |
| tests.test_photo_exports | 6 | 0 | 0 |
| tests.test_policy_portal | 2 | 0 | 0 |
| tests.test_reports_api | 10 | 0 | 0 |
| tests.test_roster_api | 3 | 0 | 0 |
| tests.test_shift_matrix_api | 8 | 0 | 0 |
| tests.test_shifts_api | 12 | 0 | 0 |
| tests.test_site_clients_api | 11 | 0 | 0 |
| tests.test_storage_profiles_api | 6 | 0 | 0 |
| tests.test_taxonomy | 12 | 0 | 0 |
| tests.test_web_security | 4 | 0 | 0 |

## Reproduksi P0

Cuplikan diagnosis Pytest ini menggunakan fixture proyek. Jalankan hanya di salinan terisolasi dengan PostGIS kosong sekali pakai. Pastikan tujuan DATABASE_URL telah diperiksa sebelum fixture dijalankan. Kedua asersi terakhir pada masing-masing fungsi diharapkan lulus setelah perbaikan.

```python
from datetime import timedelta
from tests.conftest import auth_headers
from tests.test_site_clients_api import _payload, URL, _today

def test_future_contract(client,seed):
    headers=auth_headers(client)
    r=client.post(URL,headers=headers,json=_payload(contract_start_date=str(_today()+timedelta(days=30))))
    assert r.status_code==201
    row=client.get(URL,headers=headers).json()
    assert row['kpis']['active_client_count']==0

def test_termination(client,seed,employee):
    path='/api/v1/auth/me'
    assert client.get(path,headers=employee['headers']).status_code==200
    r=client.patch('/api/v1/employees/'+employee['employee_id']+'/status',headers=auth_headers(client),json={'status':'inactive','employment_status':'terminated'})
    assert r.status_code==200
    r=client.get(path,headers=employee['headers'])
    assert r.status_code in (401,403)
```
