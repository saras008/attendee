# Aktivasi template shift per lokasi operasional

Ikuti [ADR 0019](adr/0019-template-shift-per-lokasi.md). Jadwalkan jendela pemeliharaan, hentikan penulisan dari API dan worker, lalu buat cadangan yang sudah diuji pemulihannya. Uji prosedur pada salinan terisolasi terlebih dahulu. Jangan menjalankan versi lama setelah aktivasi. Kode yang sama dapat muncul di beberapa lokasi sehingga pengembalian versi memerlukan pemulihan cadangan.

## Transisi API v1

Kirim `office_id` saat membuat template melalui `POST /api/v1/admin/shifts`.
Untuk aplikasi lama yang belum mengirimnya, server memilih lokasi hanya jika
ada tepat satu lokasi aktif yang boleh dikelola pengguna di organisasi tujuan.
Jika tidak ada pilihan atau pilihannya lebih dari satu, server mengembalikan
HTTP 422. Pilih lokasi secara eksplisit sebelum mencoba lagi.

## 1. Siapkan daftar peninjauan

Jalankan `alembic upgrade 0070_shift_review` secara terpisah sebelum menjalankan layanan yang otomatis menjalankan `alembic upgrade head`. Jika aktivasi langsung terhenti, transaksi Alembic dapat membatalkan pembuatan daftar. Jalankan kembali sampai revisi 0070 saja.

Gunakan sesi PostgreSQL operator yang berwenang. Tampilkan baris yang memerlukan keputusan untuk organisasi yang sedang ditinjau. Contoh berikut memakai variabel psql yang harus diisi operator sesuai lingkungan tujuan.

```sql
SELECT r.kind, r.record_id, r.organization_id, r.office_id,
       coalesce(d.employee_id, a.employee_id, t.employee_id) AS employee_id,
       coalesce(d.work_date, a.effective_from, t.effective_from) AS mulai,
       coalesce(d.work_date, a.effective_until, t.effective_until) AS akhir,
       coalesce(d.shift_id, a.shift_id) AS shift_id, t.rotation_id
FROM shift_site_review r
LEFT JOIN employee_daily_shifts d ON r.kind='employee_daily_shifts' AND d.id=r.record_id
LEFT JOIN employee_shift_assignments a ON r.kind='employee_shift_assignments' AND a.id=r.record_id
LEFT JOIN shift_rotation_assignments t ON r.kind='shift_rotation_assignments' AND t.id=r.record_id
WHERE r.organization_id=:'org_id' AND r.kind <> 'unused' AND r.office_id IS NULL
ORDER BY mulai, r.kind;
```

Cakupan meliputi sel kerja harian, penugasan langsung, dan penugasan rotasi yang masih berlaku atau akan datang menurut tanggal organisasi. OFF tidak memerlukan template. Minta admin memeriksa bukti penugasan untuk seluruh rentang tanggal. Jika satu rentang meliputi beberapa lokasi, selesaikan pemisahan penugasan di sistem asal sebelum melanjutkan. Jangan memakai lokasi karyawan saat ini sebagai tebakan. Jika belum dapat dipastikan, tunda aktivasi.

## 2. Catat keputusan admin

Untuk setiap keputusan yang disetujui, masukkan lokasi dan identitas admin pemberi persetujuan. Batasi akses tulis tabel ini pada operator migrasi. Operator bertanggung jawab memverifikasi identitas pemberi persetujuan. Migrasi memeriksa akun aktif, peran, organisasi dan cakupan lokasi. Pastikan setiap perintah memperbarui tepat satu baris.

```sql
UPDATE shift_site_review
SET office_id=:'office_id', actor_id=:'actor_id'
WHERE organization_id=:'org_id' AND kind=:'kind'
  AND record_id=:'record_id' AND office_id IS NULL
RETURNING kind, record_id, organization_id, office_id, actor_id;
```

Pastikan hasil berikut kosong untuk seluruh organisasi. Template yang belum digunakan dapat ditinjau sesudah aktivasi.

```sql
SELECT organization_id, kind, count(*)
FROM shift_site_review
WHERE kind <> 'unused' AND (office_id IS NULL OR actor_id IS NULL)
GROUP BY organization_id, kind;
```

## 3. Aktifkan dan verifikasi

Jalankan `alembic upgrade head`. Revisi `0071_site_shifts` memeriksa ulang penugasan sebelum membuat salinan independen. Jika pemeriksaan gagal, perbaiki keputusan di tahap 0070. Jangan menonaktifkan pemeriksaan. Setiap rotasi yang dipetakan mendapat salinan per lokasi dengan kode unik agar riwayat rotasi asal tetap utuh.

Periksa bahwa jumlah transaksi dan jadwal tetap sama. Pastikan kueri berikut menghasilkan nol baris.

```sql
SELECT a.id FROM employee_shift_assignments a
JOIN shifts s ON s.id=a.shift_id
WHERE a.office_id IS DISTINCT FROM s.office_id;
```

Periksa audit `shift.migration_resolved`, contoh jadwal terbit, draf, target staffing, patroli, dan pola Cleaning per lokasi sebelum membuka kembali penulisan. Data historis ambigu tetap merujuk template lama yang terkunci dan tersembunyi. Sel harian lampau hanya dipetakan otomatis bila bukti roster atau absensi untuk karyawan, tanggal, dan template yang sama menunjukkan tepat satu lokasi.

Admin organisasi dapat membuka **Template shift → Tinjau template lama yang belum digunakan** untuk menetapkan lokasi. Status asal dipertahankan. Kode yang bertabrakan tidak ditimpa. Gunakan **Salin dari Lokasi Lain** untuk membagikan salinan independen dari template aktif dalam organisasi yang sama.
