# 50 dan 51 · Notifikasi operasional dan izin kanal

Basis 86b6f0a dengan perubahan lokal. Koordinator Fase 5 meninjau integrasi. Persetujuan penerima, layanan pengiriman, uji perangkat dan pelepasan produksi masih terbuka.

## Jalur layanan

Sebelumnya pemberitahuan kebijakan dan SOS memakai jalur sendiri. Keduanya tetap berjalan. Masalah operasional tiket 49 dan ringkasan shift tiket 53 kini memakai [antrean persisten](../../../app/phase6/operations_notify.py) pada transaksi sumber. Kombinasi lokasi, jenis, sumber, revisi, penerima dan kanal hanya muncul sekali. Pembaruan status pengiriman tidak menerima, menyelesaikan atau mengubah kasus.

Di **Dashboard**, pilih satu lokasi dan lihat **Notifikasi operasional**. Status dipantau setiap 30 detik secara terpisah dari jalur SOS. Gunakan filter **Gagal dan ditahan**. HR organisasi dapat mengulang pengiriman gagal, mengatur izin WhatsApp untuk eskalasi penting, email untuk rekap shift dan seorang pejabat pengganti untuk push mendesak yang tidak berhasil. Pembaruan memakai versi kebijakan dan menyimpan audit. HR hanya dapat memilih penerima aktif organisasi pada lokasi tersebut. Akses email dibatasi lagi ke HR dan admin lokasi. Izin kosong secara bawaan. Setiap perubahan membatalkan percobaan lama pada aturan itu saat worker memeriksa ulang.

[Worker](../../../app/jobs/operations_delivery.py) menggunakan transaksi masing-masing untuk eskalasi, pembentukan ringkasan dan pemrosesan tiap pengiriman. Ia memeriksa ulang organisasi, lokasi, peran, masa kerja, status kasus dan izin tujuan sebelum menghubungi layanan. Push menggunakan registrasi Android dan sesi aktif. Pesan bersifat umum dengan ID pengiriman stabil. Gagal sementara dapat diulang setelah 30 dan 60 detik mengikuti siklus worker. Tiga kegagalan mengakhiri pengulangan otomatis. Maksimum enam percobaan keseluruhan dan masa antrean satu hari. Pengganti mendapat pemberitahuan terpisah tanpa pengalihan kewenangan. Pengiriman ditahan saat transport belum aktif. Status terkirim menunjukkan penerimaan oleh layanan, tanpa klaim bahwa penerima membaca pesan. Gangguan setelah layanan menerima pesan sebelum transaksi tersimpan dapat memicu pengiriman ulang dengan ID sama.

## Konfigurasi tanpa aktivasi

Jalankan [migrasi 0118](../../../migrations/versions/0118_operations_notify.py) dalam urutan rilis dan perbarui hak database melalui prosedur cluster. Mode bawaan tidak mengaktifkan pengiriman eksternal. Pengiriman Android membutuhkan persetujuan, `OPERATIONS_PUSH_ENABLED=1`, konfigurasi FCM yang telah diverifikasi serta pemasangan berkas token baca saja di worker.

WhatsApp dan email memerlukan relay lokal yang disetujui organisasi. Relay berada di luar lingkup implementasi dan tidak dijalankan dalam pengujian. Contoh overlay lokal untuk primary berikut tetap menonaktifkan kedua kanal. Pasang hanya direktori privat khusus socket, jangan memasang socket daemon Docker atau direktori dengan rahasia lain.

```yaml
services:
  notifications-worker:
    environment:
      OPERATIONS_WHATSAPP_ENABLED: "0"
      OPERATIONS_EMAIL_ENABLED: "0"
    volumes:
      - /srv/attendance/operations-relay:/run/operations:ro
```

Setelah izin tertulis dan pengujian, pengaturan bernilai `1` membuka kanal terkait hanya untuk daftar penerima yang disimpan HR. Worker membuka Unix socket `/run/operations/dispatch.sock` dengan satu objek JSON per koneksi diakhiri LF. Bidang yang tersedia adalah `delivery_id`, `organization_id`, `office_id`, `recipient_id`, `channel`, dan `template` bernilai `urgent_case` atau `shift_digest_available`. Relay tepercaya wajib memverifikasi organisasi dan kontak aktif terverifikasi, menghindari pengiriman ganda melalui `delivery_id`, memakai pesan generik tanpa melampirkan rekap dan meminta login untuk detail. Kirim balasan ASCII `sent <delivery_id>` diakhiri LF hanya bila layanan menyetujui pesan. Balasan yang tidak cocok atau timeout enam detik memicu percobaan ulang.

Untuk pemulihan, nonaktifkan izin di dashboard dan sakelar worker, pertahankan jalur SOS serta audit. Penurunan migrasi ditolak saat tabel masih berisi kebijakan atau riwayat.

## Verifikasi

- [Tes backend](../../../tests/test_operations_notify.py) memakai data sintetis dan PostGIS sementara melalui `bash scripts/test-isolated.sh tests/test_operations_notify.py tests/test_mobile_push.py`. Simulasi lokal meliputi retry, pengganti, penolakan lintas organisasi, pencabutan penerima, penutupan kasus, isolasi kegagalan sumber dan socket sintetis tanpa koneksi penyedia.
- [Tes tampilan](../../../frontend/src/components/OperationsNotifications.test.tsx) melalui `npm test -- src/components/OperationsNotifications.test.tsx` dari frontend. Tiga tes lulus untuk kegagalan pengaturan terpisah dari daftar, pergantian lokasi saat permintaan tertunda dan pembatasan pilihan penerima.
- Tujuh tes notifikasi operasional dan satu regresi push lulus, termasuk uji naik dan turun skema 0118 pada skema sementara. Tiga regresi antrean prioritas lulus. Satu simulasi putus koneksi Redis membutuhkan mode terpisah `--outage-drill` dan dilewati dalam rangkaian ini. TypeScript, ESLint untuk komponen terkait, Ruff dan pemeriksaan spasi Git lulus.
