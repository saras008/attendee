# Denominator pemenuhan shift berjalan pada Ringkasan

## Context

`GLOSSARY.md` memisahkan **Kebutuhan personel** dari **Shift terjadwal**, menegaskan bahwa izin yang disetujui tidak mengurangi kebutuhan lokasi, dan mendefinisikan **Pemenuhan shift berjalan** terhadap kebutuhan pada shift yang sedang berjalan menurut waktu lokasi. Implementasi Ringkasan sebelumnya menghitung `present / (scheduled - on_leave)` di frontend, yang mengurangi kebutuhan saat ada izin dan mencampurkan jumlah penugasan dengan jumlah slot yang harus diisi. Di sisi lain, `Office.scheduling_policy.staffing_targets` sudah menyimpan `minimum_people` per layanan, shift, dan opsional pos/area, tetapi belum dipakai oleh dashboard. Metrik lama `/admin/dashboard` (`attendance_rate`) memakai perkiraan hari kerja setelah cuti dikeluarkan, sehingga tidak dapat dipakai langsung sebagai definisi pemenuhan operasional.

## Decision

Backend `GET /api/v1/admin/dashboard/summary` menjadi satu-satunya sumber perhitungan pemenuhan:

- Denominator utama adalah `SchedulingPolicy.staffing_targets[].minimum_people` yang cocok dengan shift berjalan pada lokasi, dijumlahkan per shift dan per tujuan (`destination_id`).
- Bila tidak ada target yang berlaku pada suatu lokasi, jumlah **shift terjadwal** yang berjalan dipakai sebagai fallback dan ditandai sebagai perkiraan di UI.
- Izin/sakit/cuti yang disetujui **tidak** mengurangi kebutuhan, sehingga tetap menjadi kekurangan sampai pengganti check-in valid.
- Satu petugas hadir mengalokasikan maksimal satu slot; catatan **Perlu tinjauan** belum mengisi slot dan bukan alpa; pemenuhan dibatasi maksimal 100%.
- Perhitungan memakai `Office.timezone` untuk menentukan shift berjalan, termasuk shift malam yang mulai kemarin.

## Considered options

- **Pertahankan `present / (scheduled - on_leave)` di frontend** — ditolak karena bertentangan dengan `GLOSSARY.md`, memindahkan keputusan domain ke UI, dan menyembunyikan kekurangan akibat izin.
- **Wajibkan `minimum_people` tanpa fallback** — ditolak karena banyak lokasi belum mengonfigurasi target; Ringkasan akan menampilkan "tidak ada data" alih-alih perkiraan yang jelas diberi label.
- **Pakai `attendance_rate` dari `/admin/dashboard`** — ditolak karena mengukur kehadiran terhadap perkiraan hari kerja (mengeluarkan cuti), bukan pemenuhan kebutuhan shift berjalan.

## Consequences

- Angka pemenuhan Ringkasan dapat berbeda dari `attendance_rate` lama dan dari angka sebelum perubahan ini; ini adalah perubahan definisi, bukan koreksi bug sesaat.
- Lokasi dengan `staffing_targets` perlu memastikan nilainya mutakhir agar KPI pemenuhan akurat; lokasi tanpa target melihat penanda "perkiraan dari shift berjalan".
- Pemisahan **Kebutuhan personel** dan **Shift terjadwal** tercatat di `GLOSSARY.md`.
- Klasifikasi `BKO pengganti` vs `BKO tambahan` dan peringatan SOS/patroli/cleaning masih menunggu integrasi data backend tersendiri.
