# Sumber dan mode Laporan

`GLOSSARY.md` memisahkan **Monitoring Operasional**, **Rekap**, dan **Tata kelola** di bawah **Laporan**, dan ADR `0002` menetapkan `/api/v1/admin/dashboard/summary` sebagai satu-satunya sumber **Pemenuhan shift berjalan**. Kami memutuskan tab Laporan sebagai payung tiga mode pada satu rute `/reports?mode=...`, dengan satu metrik satu sumber berwenang serta backend yang menentukan mode dan cakupan yang tersedia, agar definisi angka tidak tercampur dan keputusan wewenang tidak berpindah ke frontend.

## Considered options

- **Satu endpoint `/client-portal/overview` untuk semua peran dengan tab pratinjau di frontend** — ditolak karena bertentangan dengan ADR `0002`, tidak mencakup `supervisor`, dan menjadikan simulasi peran di UI sebagai pengganti otorisasi backend.
- **Memakai `present / expected` lama sebagai "Pemenuhan shift"** — ditolak karena mengukur **Kehadiran terhadap karyawan aktif**, bukan kebutuhan personel pada **shift berjalan**.
- **Ekspor Excel/PDF/print, penjadwalan otomatis, dan custom report builder** — belum direncanakan; hanya ekspor CSV untuk **Rekap** yang masuk cakupan.

## Consequences

- **Monitoring Operasional** internal membaca `/admin/dashboard/summary`, sedangkan `client_viewer` membaca `/client-portal/overview` yang berskala **Kontrak layanan**; kedua sumber tidak digabung dalam satu KPI.
- **Rekap** mengaktifkan `report_payload` lewat route `/reports/attendance` dengan ekspor CSV; **Tata kelola** tetap memakai `/reports/governance` (Super Admin saja).
- Filter dinyatakan di query URL dan divalidasi server-side. Nav "Laporan" terlihat untuk `reports.read` atau `client_portal.read`, tetapi backend tetap menolak mode yang tidak diizinkan.
- `docs/PHASE6.md`, `docs/multi-model-vibe-coding-context.md`, dan `docs/web-dashboard.md` perlu diselaraskan agar tidak menjanjikan tampilan atau fitur yang belum terwujud.
