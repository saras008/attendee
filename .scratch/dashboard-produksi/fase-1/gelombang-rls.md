# Tiket 05 · Inventaris RLS dan hak baca

31 Desember 2026 · Salinan kerja 0bab090 dengan perubahan lokal. Verifikasi otomatis oleh Codex pada PostGIS 16 sekali pakai. [Tiket](../issues/05-rlswave.md) · [Inventaris SQL](../../../scripts/rls-inventory.sql) · [Uji](../../../tests/test_rls.py)

## Dua gelombang

1. Pada 0093 peran smart_attendance_report memiliki SELECT tingkat tabel untuk seluruh 111 tabel publik. Sebanyak 45 tabel aplikasi tanpa RLS ikut terbaca. [0094](../../../migrations/versions/0094_report_grants.py) mencabut SELECT pada 45 tabel tersebut serta audit_logs dan menghentikan pemberian hak otomatis untuk tabel baru yang dibuat oleh peran migrasi di public. Migrasi menolak jika prasyarat hak langsung atau hak bawaan tidak ditemukan.
2. [0095](../../../migrations/versions/0095_security_reader.py) membatasi metadata peramban, pemberitahuan perangkat dan lima jenis kejadian keamanan untuk [worker penghitung](../../../app/security/security_reader.py). HR tanpa batas lokasi melihat organisasi sendiri. Supervisor, admin lokasi dan HR terbatas hanya melihat baris sendiri. Audit menggunakan pelaku kejadian. Status akun, organisasi dan peran diperiksa pada setiap pernyataan. Pembaca tidak mendapat hash peramban, isi pemberitahuan atau muatan audit.

## Hasil dan pengecualian

Empat uji lulus melalui `scripts/test-isolated.sh tests/test_rls.py`. Login baru nonpemilik tanpa BYPASSRLS, pergantian organisasi pada satu koneksi, kombinasi HR dan supervisor, pencabutan HR, larangan tulis dan kolom privat diuji. Pembuatan tabel baru tidak memberikan hak baca otomatis. Upgrade 0093 → 0095, downgrade 0095 → 0093 dan upgrade ulang hingga bootstrap berhasil. Perbandingan 111 baris katalog setelah rollback identik untuk nama tabel, RLS, keberadaan kolom organisasi, SELECT peran lama dan nama kebijakan. UI tidak berubah untuk tiket ini.

- **Pilot lokasi** mengikuti [04](rls.md). **Metadata** diuji dengan login baru. Keduanya memerlukan login terpisah tanpa kepemilikan tabel, akses SQL pengguna, keanggotaan silang atau hak pelaporan lama. Identitas dalam parameter transaksi wajib berasal dari pekerjaan tepercaya.
- **Kebijakan lama** hanya membatasi organisasi melalui parameter koneksi. Belum ada bukti per tabel untuk lokasi, kontrak, data privat atau hak tindakan. Jangan berikan peran lama kepada pengguna atau worker baru. Verifikasi tiap kelompok dan batasi kolom sebelum aktivasi.
- **Ditutup** berarti SELECT dicabut dari pelaporan lama. Tabel tanpa organisasi membutuhkan relasi induk atau pemeriksaan sistem khusus. Tabel berorganisasi tetap membutuhkan pembatasan per tindakan dan pengujian worker sebelum dibuka. Aplikasi pemilik tetap memeriksa akses pada server.
- **Sistem** mencakup metadata Alembic dan referensi spasial PostGIS tanpa data pengguna. Keduanya tidak diubah.

## Pemulihan

Hentikan worker dan cabut keanggotaan sebelum rollback. Downgrade 0095 mempertahankan RLS audit yang sudah ada. Downgrade 0094 memulihkan akses lama yang luas termasuk tabel rahasia. Isolasi semua pemegang peran lama terlebih dahulu. Periksa ACL aktual, hak warisan, hak kolom dan peran pembuat tabel lain bersama DBA sebelum menerapkan di staging bersama. Jangan jalankan ulang helper historis apply_rls setelah 0094 karena dapat memberikan kembali SELECT. Tidak ada perubahan produksi.

## Katalog 0095

Kolom Baca menunjukkan SELECT tingkat tabel milik smart_attendance_report. Hak kolom peran baru terpisah.

| Tabel | Organisasi | RLS | Baca | Kebijakan | Bukti atau pengecualian |
|---|---|---|---|---|---|
| alembic_version | Tidak | Tidak | Ya | — | Sistem |
| announcement_receipts | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| announcements | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| apk_risk_events | Ya | Tidak | Tidak | — | Ditutup |
| attendance_approvals | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_audit_logs | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_breaks | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_correction_requests | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_events | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_evidence_artifacts | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_exceptions | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_offline_grants | Tidak | Tidak | Tidak | — | Ditutup |
| attendance_policies | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_policy_versions | Ya | Tidak | Tidak | — | Ditutup |
| attendance_records | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_sessions | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| attendance_sync_batches | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| audit_logs | Ya | Ya | Tidak | security_metadata, tenant_isolation | Metadata |
| billing_runs | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| biometric_audit_logs | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| biometric_model_catalog | Tidak | Tidak | Tidak | — | Ditutup |
| biometric_profiles | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| biometric_templates | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| biometric_verification_attempts | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| biometric_verification_sessions | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| bko_assignments | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| checkout_overrides | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| cleaning_activities | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| cleaning_area_assignments | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| cleaning_area_templates | Ya | Tidak | Tidak | — | Ditutup |
| cleaning_areas | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| cleaning_package_members | Tidak | Tidak | Tidak | — | Ditutup |
| cleaning_standard_rollouts | Tidak | Tidak | Tidak | — | Ditutup |
| cleaning_standard_versions | Tidak | Tidak | Tidak | — | Ditutup |
| cleaning_week_pattern_runs | Tidak | Tidak | Tidak | — | Ditutup |
| cleaning_week_patterns | Ya | Tidak | Tidak | — | Ditutup |
| client_companies | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| client_company_users | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| client_service_contracts | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| command_notifications | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| company_holidays | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| departments | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| device_challenges | Ya | Tidak | Tidak | — | Ditutup |
| device_notices | Ya | Ya | Tidak | security_metadata | Metadata |
| device_replacements | Ya | Tidak | Tidak | — | Ditutup |
| driver_alerts | Ya | Tidak | Tidak | — | Ditutup |
| driver_corrections | Tidak | Tidak | Tidak | — | Ditutup |
| driver_document_archive | Ya | Tidak | Tidak | — | Ditutup |
| driver_duties | Ya | Tidak | Tidak | — | Ditutup |
| driver_files | Ya | Tidak | Tidak | — | Ditutup |
| driver_licenses | Ya | Tidak | Tidak | — | Ditutup |
| driver_orders | Ya | Tidak | Tidak | — | Ditutup |
| driver_permits | Ya | Tidak | Tidak | — | Ditutup |
| driver_placements | Ya | Tidak | Tidak | — | Ditutup |
| driver_transfers | Ya | Tidak | Tidak | — | Ditutup |
| driver_trips | Ya | Tidak | Tidak | — | Ditutup |
| driver_vehicles | Ya | Tidak | Tidak | — | Ditutup |
| employee_daily_shifts | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| employee_offices | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| employee_schedule_assignments | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| employee_shift_assignments | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| employees | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| face_enrollment_attempts | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| face_enrollment_sessions | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| guard_checkpoints | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| installation_keys | Ya | Tidak | Tidak | — | Ditutup |
| leave_absences | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| leave_requests | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| offices | Ya | Ya | Ya | office_reader_scope, tenant_isolation | Pilot lokasi |
| organizations | Tidak | Tidak | Tidak | — | Ditutup |
| patrol_route_assignments | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| patrol_route_checkpoints | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| patrol_route_skips | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| patrol_routes | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| patrol_scans | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| patrol_weekly_pattern_revisions | Tidak | Tidak | Tidak | — | Ditutup |
| patrol_weekly_patterns | Tidak | Tidak | Tidak | — | Ditutup |
| personal_bindings | Ya | Tidak | Tidak | — | Ditutup |
| photo_backups | Ya | Tidak | Tidak | — | Ditutup |
| photo_exports | Ya | Tidak | Tidak | — | Ditutup |
| photo_reviews | Ya | Tidak | Tidak | — | Ditutup |
| policy_notices | Ya | Tidak | Tidak | — | Ditutup |
| positions | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| refresh_tokens | Tidak | Tidak | Tidak | — | Ditutup |
| report_editions | Tidak | Tidak | Tidak | — | Ditutup |
| report_files | Tidak | Tidak | Tidak | — | Ditutup |
| report_overtime_requests | Tidak | Tidak | Tidak | — | Ditutup |
| roles | Tidak | Tidak | Tidak | — | Ditutup |
| roster_assignments | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| roster_handovers | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| roster_posts | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| security_profiles | Ya | Tidak | Tidak | — | Ditutup |
| shift_exception_requests | Tidak | Tidak | Tidak | — | Ditutup |
| shift_rotation_assignments | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| shift_rotation_items | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| shift_rotations | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| shift_schedule_weeks | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| shift_site_review | Ya | Tidak | Tidak | — | Ditutup |
| shifts | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| sos_events | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| spatial_ref_sys | Tidak | Tidak | Ya | — | Sistem |
| storage_profiles | Tidak | Tidak | Tidak | — | Ditutup |
| user_devices | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| user_roles | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| user_saved_views | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| users | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| visitor_logs | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| web_browsers | Ya | Ya | Tidak | security_metadata | Metadata |
| web_challenges | Ya | Tidak | Tidak | — | Ditutup |
| work_schedule_days | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
| work_schedules | Ya | Ya | Ya | tenant_isolation | Kebijakan lama |
