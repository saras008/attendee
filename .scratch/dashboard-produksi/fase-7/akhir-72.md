# 72 · Perpanjangan dan akhir kontrak

Basis lokal 86b6f0a dengan perubahan kerja. Verifikasi sintetis oleh agen siklus kontrak. Tidak ada pengiriman ke pihak luar atau aktivasi produksi.

## Alur kerja

Buka **Lokasi operasional → Kontrak → Perpanjangan dan penyelesaian** untuk kontrak yang memiliki tanggal akhir. HR organisasi atau Super Admin meninjau personel, tugas terbuka dan pengaduan. Catat rencana penempatan ulang, penanganan pekerjaan, rekap dan tagihan akhir. Pada layanan umum daftar personel mengikuti roster lokasi dan layanan sejak H-30 termasuk tugas mendatang. Roster belum membedakan pemilik kontrak di lokasi bersama sehingga petugas harus memeriksa penempatan sebelum melakukan mutasi. Driver memakai penempatan kontrak pada hari akhir. Tidak ada pemutusan hubungan kerja, penutupan perkara, mutasi atau pembayaran otomatis.

[Pengingat](../../../app/site_clients/lifecycle.py) memakai waktu lokal lokasi, H-120/90/60/30/14/7 dan hari terakhir. Enam ambang sebelum hari terakhir dapat diatur antara 1 dan 366 hari. Antrean notifikasi reguler memeriksa setiap jam dan menghindari duplikasi dengan pengingat Driver memakai kunci yang sama. Penerima adalah HR aktif organisasi. Pengiriman fisik dan pemulihan sesudah pekerja berhenti seharian belum diuji. Tinjau kalender secara manual bila melewatkan hari pemicu.

[API](../../../app/site_clients/renewals.py) menyimpan usulan dengan referensi dokumen dan mewajibkan persetujuan pengelola lain sebelum akhir masa berlaku. Perubahan tanggal melalui formulir lama tidak boleh memperpanjang kontrak atau menghilangkan batasnya. Kontrak yang telah berakhir tetap menjadi riwayat. Jika layanan dimulai kembali, daftarkan kontrak baru. Persetujuan tidak mengganti ID. Perubahan amandemen selama pengajuan mengharuskan pengajuan ulang. Penugasan roster, BKO, pos, patroli dan pembuatan roster Cleaning memeriksa periode berdasarkan tanggal tugas ketika lokasi dan layanan memiliki kontrak. Lokasi internal tanpa kontrak tetap dapat beroperasi.

## Penyelesaian

Monitoring langsung berakhir setelah hari terakhir. [Portal penyelesaian](<../../../frontend/src/app/(portal)/client-portal/settlement.tsx>) memeriksa akun, keanggotaan klien, lokasi, profil dan durasi pada setiap permintaan. Bawaan 30 hari dapat diubah melalui persetujuan menjadi 0–365 hari. Penangguhan atau pencabutan hak segera menutup akses. Informasi hanya meliputi lokasi, layanan, tanggal dan maksimal 50 ringkasan pengaduan terkait dari masa kontrak bila fitur pengaduan dibuka. Tidak ada perluasan izin penerbitan laporan, unduh, foto, penagihan atau perubahan klien. Kewenangan dokumen dan Finance mengikuti tiket masing-masing. Gunakan alur khusus Driver untuk konfirmasi lembur dan dokumen Driver. [Bukti 77](kontrak-69-77.md) mengenai pengaktifan ulang kontrak hanya berlaku setelah penangguhan. Tanggal akhir tidak dapat diperpanjang dari editor lama.

## Bukti dan pemulihan

Dua putaran pengujian backend menggunakan scripts/test-isolated.sh dengan PostgreSQL/PostGIS 16 sementara. Masing-masing lulus empat tes dengan sebagian cakupan sama. [Regresi 72](../../../tests/test_contract_renewals.py) menguji pengingat ganda termasuk jalur Driver, pemisahan organisasi, penolakan perpanjangan langsung dan persetujuan sendiri, pengajuan usang, penugasan sebelum dan sesudah kontrak serta penyelesaian dua hari yang kosong kembali hari ketiga. [Regresi 77](../../../tests/test_service_complaints.py) memeriksa pencabutan akses setelah akhir kontrak. Regresi lain mencakup amandemen tengah periode, pembaruan lokasi, Security dan Cleaning. Empat tes web lulus termasuk [keputusan dan pergantian sesi](<../../../frontend/src/app/(portal)/offices/renewal.test.tsx>), bersama TypeScript, ESLint dan Ruff terarah.

Terapkan [0127_renew](../../../migrations/versions/0127_renew.py) setelah 0126_pic. Sinkronkan hak peran, pekerja dan API kedua host. Jika ada anomali, tahan pengajuan dan akses portal, periksa audit, pertahankan riwayat dan gunakan versi kompatibel. Downgrade menolak membuang keputusan.
