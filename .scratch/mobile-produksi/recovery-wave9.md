# Pemulihan dan antrean lintas versi · gelombang 9

1 Januari 2027 WIB · basis API 86b6f0a dengan perubahan lokal. Seluruh data sintetis, PostGIS sementara bertanda unik, tanpa akses produksi atau instalasi perangkat. Tidak ada perubahan skema atau konfigurasi layanan. Hasil ini tidak memberi izin pilot maupun distribusi.

## [26 · Pemulihan](issues/26-pemulihan.md)

[Simulasi T20](../../scripts/recovery_drill.py) kini mengubah status akun, isi hasil batch dan hash bukti satu per satu pada kandidat. Jumlah baris tidak berubah. Masing-masing uji harus memicu penolakan rekonsiliasi untuk penyebab yang diharapkan lalu membatalkan perubahan dalam savepoint. Sesudah rekonsiliasi sah, versi token seluruh pengguna harus meningkat dan tidak boleh tersisa token penyegaran aktif.

Saat replika baru pulih, simulasi menjeda penerapan WAL pada replika kandidat saja, membuat titik pemulihan tambahan dan membaca tanda terima. Akses harus menghasilkan HTTP 503 dengan kode `receipt_pending`. Replay dilanjutkan melalui blok `finally`. Permintaan yang sama harus mengembalikan HTTP 200 dengan keputusan tetap `pending_review`. Waktu ini termasuk dalam RTO. [Panduan pemulihan](../../docs/BACKUP_RESTORE_RUNBOOK.md) memuat prosedur dan batas operasional.

[Hasil T20 tersanitasi](verification-26-wave9.json) · lulus dengan salinan kedua pada mount sementara terpisah. RPO 59,075 detik dan RTO 439,873 detik (7 menit 19,873 detik) memenuhi batas 900 dan 7.200 detik. Rekonsiliasi 42 tabel, satu foto sintetis, nol kehilangan dan nol duplikasi. Dua pemeriksaan kesiapan awal belum berhasil sebelum dua respons 200 berturut-turut. Kasus perbedaan akun, hasil transaksi dan hash, pencabutan sesi serta penolakan saat replay tertinggal seluruhnya lulus. Citra lokal `smart-attendance-api:latest` dipakai khusus untuk pengujian salinan kedua. Satu uji penyiapan SOS lulus dengan dua peringatan deprekasi. Simulasi menggunakan satu host bersama.

## [37 · Perpindahan API](issues/37-rollback.md)

[Simulasi rollback](../../scripts/rollback_drill.py) menyimpan payload SOS eksplisit dari kandidat untuk pertama kali dikirim pada API 0bab090, lalu payload minimal dari versi itu untuk pertama kali dikirim saat kandidat kembali. Cek isi, lokasi, versi payload, ID dan status duplikat. Pengulangan harus mengembalikan ID yang sama. API pembanding lama tetap tidak direkomendasikan untuk promosi karena tidak memverifikasi seluruh perubahan isi seperti kandidat.

[Dua pengujian antrean](../../scripts/test_rollback_queue.py) lulus. Dua peralihan mempertahankan enam kunci unik. Lima kondisi negatif mencakup operasi hilang, perubahan isi, perubahan lokasi, versi salah dan pengakuan penerimaan prematur. Pemeriksaan ini menguji berkas simulasi dalam proses Python. Antrean APK aktual memerlukan pengujian tersendiri.

**Latihan PostGIS lintas versi lulus.** Migrasi maju mencapai `0116_overtime_snapshot`. API kandidat, pembanding lalu kandidat kembali mempertahankan masing-masing 2, 4 dan 6 ID SOS unik secara kumulatif. Kedua operasi tertunda diterima satu kali setelah perpindahan. Sesi mobile lama tetap bisa membaca ringkasan. Penerbitan dan pembatalan sesi absensi berhasil pada ketiga tahap. Portal dapat diaktifkan dan dimatikan tanpa membuka billing. Setelah simulasi skema rusak di klon, pemulihan ke klon lain menghasilkan revisi, data personel, tiga sesi absensi dan enam SOS yang sama tanpa perubahan sumber. Tidak dilakukan downgrade.

## Pengulangan

Jalankan satu per satu pada host pengujian dengan citra Docker lokal yang dipersyaratkan. Jangan simpan log mentah atau dump dalam tiket.

```sh
.venv/bin/python -m unittest scripts.test_rollback_queue
bash scripts/test-isolated.sh --recovery-copy-drill
bash scripts/test-isolated.sh --rollback-drill
```

Batas verifikasi tetap mencakup kelas perangkat, pembaruan dua APK staging bertanda tangan tetap, penentuan versi API yang benar-benar didukung, pengujian lintas host, penyimpanan objek aktual, cadangan harian, kunci terpisah, pengalihan trafik, dan latihan operasional DBA/SRE.
