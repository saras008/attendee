# Tiket 32 · Jurnal staging lintas sesi

[PilotVault](../../mobile/tool/pilot_vault.dart) menyimpan riwayat percobaan selama jendela uji menggunakan penyimpanan aplikasi Android dan FlutterSecureStorage. Hanya instrumentasi staging yang mengimpor helper ini. APK karyawan biasa tetap tanpa pengumpulan otomatis. Tidak ada pengiriman data, endpoint baru, SDK atau perubahan skema. [Kontrak dan sumber server](feed-wave12.md) tetap berlaku.

## Pemakaian oleh runner staging

Di harness Flutter yang diotorisasi di direktori mobile/tool, impor `pilot_vault.dart` dan gunakan ApiClient yang sama dengan repository. Sediakan namespace UUID v4 acak per peserta dan jendela, UUID organisasi dan lokasi sesuai manifest operator, nomor build, batas UTC dan jumlah segmen yang ditetapkan sebelum mulai. Gunakan namespace yang sama setelah aplikasi dibuka kembali. Setiap sesi harus memakai akun, binding, API, nomor build dan jendela yang sama. Kewenangan dan cakupan tetap diperiksa server.

```dart
Future<PilotVault> openWindow() => PilotVault.open(
  client: client,
  namespace: namespace,
  organization: organization,
  site: site,
  build: build,
  start: startUtc,
  end: endUtc,
  count: 2,
);

// Sesi 1. Skenario uji menunggu pengajuan dan menangani hasil luring yang diharapkan.
await (await openWindow()).capture(0, runOfflineSubmission);

// Sesi 2 setelah jaringan pulih. Gunakan antrean yang memang sedang diuji.
await (await openWindow()).capture(1, () async {
  await repository.syncPending();
});

// Setelah jendela ditutup, cocokkan hasil di memori tanpa mencetak isinya.
final vault = await openWindow();
final history = await vault.finish(eligibleSync: measuredNetworkRecovery);
await verifyInMemory(history);
await vault.discard();
```

Fungsi skenario dan pemeriksaan pada contoh disediakan harness. Jalankan langkah sesuai sesi dan waktu yang ditentukan. `measuredNetworkRecovery` berisi alias transaksi dan waktu pemulihan koneksi UTC yang benar-benar diamati. Abaikan parameter jika tidak diukur. Hindari sinkronisasi lain yang berjalan di luar segmen atau operasi tanpa await. Jika tidak ada cakupan lengkap, tahan hasil. `finish()` menyusun ulang ClientWindow yang sama saat diulang dan mempertahankan setiap retry dengan alias yang sama. Jangan mencetak JSON atau menyimpannya ke penyimpanan publik. Pemakaian pada pekerja privat mengikuti prosedur 12.

## Perlindungan dan pembersihan

- [Rangkaian segmen](../../mobile/tool/pilot_segments.dart) mengikat hash v2 ke URL API, pemilik, binding, namespace dan parameter rencana. Segmen lama v1 tidak digunakan ulang. Hanya alias transaksi, waktu, hasil percobaan dan penanda konsistensi disegel. Nama berkas memuat batas kedaluwarsa, digest dan nomor segmen.
- Satu reservasi memakai ProcessLock yang sama pada engine Android satu proses. Setiap slot disegel dengan AES-256-GCM dan nama slot sebagai data autentikasi. Kunci disimpan di namespace Android terpisah dengan reset otomatis mati. Kunci diganti saat komit. Berkas sementara ditulis dan di-flush sebelum rename. Jika proses terhenti di tengah penulisan, slot rusak atau kunci hilang, pengamatan ditolak. Jangan mengulangi transaksi bisnis semata-mata karena penyimpanan observasi gagal. Gunakan namespace baru untuk pengujian baru.
- Batas jendela mengikuti retensi antrean lokal tujuh hari sejak awal. Gunakan beberapa jendela pendek untuk pilot dua minggu. Setelah batas itu akses ditolak. Pembukaan vault berikutnya membersihkan berkas kedaluwarsa beserta kunci terkait. Pembersihan ini bergantung pada pemanggilan berikutnya, tanpa penjadwal sistem.
- Panggil `await vault.discard()` saat selesai atau persetujuan dicabut. Bisa dipanggil pada handle semula setelah logout atau pada handle yang baru dibuka dengan rencana dan akun yang sama. Hanya slot dan kunci rencana itu yang dihapus, termasuk berkas sementara. Antrean absensi, arsip foto dan token sesi tidak ikut dihapus.

## Verifikasi

Dari direktori mobile jalankan

```sh
dart analyze tool/pilot_vault.dart tool/pilot_vault_test.dart tool/pilot_segments.dart
flutter test --no-pub --concurrency=1 -r expanded tool/pilot_vault_test.dart tool/pilot_segments_test.dart test/features/attendance/attendance_repository_test.dart
```

Analyzer bersih dan 21 tes lulus. [Sebelas tes vault](../../mobile/tool/pilot_vault_test.dart) menggunakan berkas temporer dan AES-GCM nyata dengan plugin penyimpanan kunci tiruan. Tiga tes segmen dan tujuh tes repository termasuk pengiriman ulang bertanda tangan dengan transport tiruan. Belum ada pembuktian fisik Android KeyStore, penghentian proses OS, restart lintas engine, worker latar otomatis, pengangkutan privat ke sumber server, diagnostik vendor 11 atau latihan piket. Tiket masih parsial.

## Tanda terima sinkronisasi

Pada staging, panggil `await vault.sync(deliver, eligibleSync: times)` hanya sesudah jendela ditutup. Fungsi deliver menerima byte UTF-8 dan harus menunggu satu tanda terima dari kanal privat yang sah. Kirim byte persis tanpa baris tambahan atau serialisasi ulang. Integrator menyediakan kanal yang mengautentikasi pengirim dan tujuan. Belum ada pengiriman otomatis atau koneksi ke layanan luar.

Contoh [penerima staging](../../scripts/pilot_receive.py) di sisi operator, dengan direktori privat 0700, rencana yang disetujui sebelumnya dan masukan dari kanal terautentikasi melalui stdin.

```sh
APP_ENV=staging .venv/bin/python -m scripts.pilot_receive \
  --source "$PRIVATE" --organization "$ORG" --namespace "$NAMESPACE" < "$PRIVATE_INPUT"
```

Gunakan namespace yang disahkan lewat kanal terpisah. Penerima memeriksa waktu, peserta, versi dan lokasi, menulis berkas privat tanpa menimpa, lalu mengembalikan satu baris SHA-256. Abaikan akhir baris stdout saat mengembalikan teks tanda terima. Penerimaan ulang byte yang identik menghasilkan tanda terima yang sama. Perubahan isi untuk namespace sama ditolak. Tanda terima hanya membuktikan kesesuaian byte dengan penerima yang dipercaya. Pemeriksaan kepemilikan dan penerimaan absensi di database masih wajib.

Jika sambungan putus, tanda terima berbeda atau sesi berubah, jangan menganggap berkas sudah diterima. Buka kembali rencana yang sama dan kirim ulang isi identik dalam waktu lima menit. Data lokal tetap ada sampai dibersihkan secara eksplisit atau kedaluwarsa. Amankan dan bersihkan berkas privat di sisi operator sesuai retensi yang disetujui, termasuk masukan sementara. Empat [tes penerima](../../scripts/test_pilot_receive.py) dan satu [tes lintas bahasa](../../scripts/test_pilot_history_contract.py) lulus dengan data sintetis.

## Menggabungkan hasil sebelum publikasi staging

Dengan persetujuan dan kanal privat operator, tempatkan keluaran JSON dari setiap `vault.finish()` di direktori sumber tepercaya sebagai `<org>.<namespace>.client.json`. Gunakan UUID kanonis organisasi dan namespace rencana. Kanal harus mengautentikasi asal berkas dan menjamin kecocokan dengan peserta. Nama berkas sendiri tidak membuktikan asal. Pertahankan `<org>.private.json` dan `<org>.server.json` menurut [format sebelumnya](feed-wave12.md). Jangan menyimpan identitas atau kunci mentah di direktori panel.

```sh
.venv/bin/python -m scripts.pilot_feed --database --participant-windows \
  --organization "$ORG" --cohort "$SITE/$BUILD" --source "$PRIVATE" --output "$REPORTS"
```

Ulangi opsi cohort untuk setiap kelompok yang diizinkan. [Pekerja](../../scripts/pilot_feed.py) membaca semua peserta dari rencana. Berkas agregat lama tidak menggantikan peserta yang belum melapor. Semua pengamatan harus memakai jendela sama yang berakhir paling lama lima menit lalu. Total masukan peserta terserialisasi dibatasi 4 MiB. Gunakan jendela pendek. Riwayat kosong harus dikirim secara eksplisit bila memang tidak ada percobaan. Agregasi mempertahankan semua retry dan menolak alias transaksi yang dipakai dua peserta. [Rekonsiliasi](../../app/services/pilot_sources.py) memeriksa kecocokan pemilik jika alias dijumpai di server, dengan pengukuran penerimaan tanpa riwayat tetap mengikuti evaluasi sebelumnya. Tidak ada ID peserta tambahan di ekspor panel.

Kode keluar 2 berarti masukan bermasalah. Kode 0 masih memerlukan pemeriksaan metrics_hold, cakupan observasi dan penilaian operator. Pengiriman otomatis perangkat dan pengumpulan di latar belakang belum tersedia. Tiga [tes pekerja](../../scripts/test_pilot_feed.py) serta sepuluh tes PostGIS terisolasi untuk [sumber](../../tests/test_pilot_sources.py) dan [ekspor](../../tests/test_pilot_feed.py) lulus.
