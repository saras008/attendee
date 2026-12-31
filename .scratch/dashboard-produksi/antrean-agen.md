# Antrean implementasi per agen

[Aturan pembagian](pembagian-agen.md) · [Status dan bukti](implementation-progress.md) · [Peta dependensi](dependency-map.md)

69 tiket terbuka. Attendance 14 · Shifts 8 · Signals 21 · Koordinator 9 · Pemilik kewenangan 17

Kolom langkah memeriksa prasyarat langsung. Triage belum berarti pekerjaan sudah dimulai. Persetujuan operasional dan rilis tetap mengikuti tiket masing-masing.

| Penanggung jawab | Tiket | Fase | Prioritas | Langkah |
|---|---|---|---|---|
| Attendance | [60 · Verifikasi SOS hingga respons](issues/60-sos.md) | 6 | P0 | Tunggu 50, 54 |
| Attendance | [65 · Pisahkan mode Driver dan kapasitas](issues/65-driver.md) | 6 | P0 | Tunggu 54 |
| Attendance | [66 · Verifikasi hari kerja Driver](issues/66-duty.md) | 6 | P0 | Tunggu 65 |
| Attendance | [83 · Ganti asumsi hari kerja Billing](issues/83-billbase.md) | 9 | P0 | Tunggu 69, 67, 68 |
| Attendance | [55 · Pantau kehadiran di pos](issues/55-post.md) | 6 | P1 | Tunggu 54 |
| Attendance | [56 · Verifikasi patroli per putaran](issues/56-patrol.md) | 6 | P1 | Tunggu 55 |
| Attendance | [57 · Serahkan pos dan buku mutasi](issues/57-book.md) | 6 | P1 | Tunggu 55 |
| Attendance | [59 · Terbitkan laporan insiden](issues/59-incident.md) | 6 | P1 | Tunggu 49, 54 |
| Attendance | [64 · Verifikasi QR dan bukti area](issues/64-qr.md) | 6 | P1 | Tunggu 61 |
| Attendance | [75 · Ukur hasil Manpower terverifikasi](issues/75-manpower.md) | 6 | P1 | Tunggu 54 |
| Attendance | [58 · Kelola kunjungan lokasi](issues/58-guest.md) | 6 | P2 | Tunggu 55, 10 |
| Attendance | [94 · Simulasikan nominal dan kompensasi BKO](issues/94-paycalc.md) | 9 | P2 | Tunggu 93 |
| Attendance | [95 · Sahkan payroll secara independen](issues/95-paylock.md) | 9 | P2 | Tunggu 94 |
| Attendance | [96 · Sediakan slip mobile pribadi](issues/96-payslip.md) | 9 | P2 | Tunggu 95 |
| Koordinator | [100 · Periksa konfigurasi rilis](issues/100-hard.md) | 1 | P0 | Implementasi lokal |
| Koordinator | [69 · Pertahankan kontrak dan tanggal efektif](issues/69-contract.md) | 7 | P0 | Implementasi lokal |
| Koordinator | [89 · Isolasi antrean prioritas](issues/89-worker.md) | 10 | P0 | Implementasi lokal |
| Koordinator | [107 · Otomatiskan pemeriksaan rilis](issues/107-pipeline.md) | 10 | P0 | Implementasi lokal |
| Koordinator | [105 · Perluas uji beban dan lonjakan](issues/105-load.md) | 10 | P0 | Tunggu 101 |
| Koordinator | [72 · Kelola akhir kontrak](issues/72-renew.md) | 7 | P1 | Tunggu 69, 50 |
| Koordinator | [84 · Simulasikan draf tagihan](issues/84-billing.md) | 9 | P1 | Tunggu 83, 78, 03 |
| Koordinator | [106 · Optimalkan query dan cache terukur](issues/106-perf.md) | 10 | P1 | Tunggu 105 |
| Koordinator | [85 · Sahkan dan terbitkan tagihan](issues/85-invoice.md) | 9 | P2 | Tunggu 84 |
| Pemilik kewenangan | [10 · Tetapkan retensi per kategori](issues/10-privacy.md) | 1 | P0 | Keputusan manusia |
| Pemilik kewenangan | [14 · Validasi sebelum aktivasi biometrik](issues/14-bio.md) | 1 | P0 | Keputusan manusia |
| Pemilik kewenangan | [101 · Pantau dependensi dan peringatan](issues/101-metrics.md) | 10 | P0 | Keputusan manusia |
| Pemilik kewenangan | [03 · Tambahkan profil kewenangan baru](issues/03-roles.md) | 2 | P1 | Keputusan manusia |
| Pemilik kewenangan | [74 · Verifikasi kelulusan Driver outsourcing](issues/74-drivergate.md) | 6 | P0 | Tunggu 66, 68, 73 |
| Pemilik kewenangan | [102 · Buktikan pencadangan menyeluruh](issues/102-backup.md) | 10 | P0 | Tunggu 10 |
| Pemilik kewenangan | [103 · Simulasikan pemulihan terisolasi](issues/103-restore.md) | 10 | P0 | Tunggu 102, 101 |
| Pemilik kewenangan | [104 · Latih gangguan dan pemeliharaan](issues/104-fail.md) | 10 | P0 | Tunggu 89, 101 |
| Pemilik kewenangan | [108 · Latih rollback versi](issues/108-rollback.md) | 10 | P0 | Tunggu 107, 103 |
| Pemilik kewenangan | [109 · Ukur ketersediaan layanan](issues/109-slo.md) | 10 | P0 | Tunggu 101 |
| Pemilik kewenangan | [110 · Verifikasi UAT per peran](issues/110-uat.md) | 11 | P0 | Tunggu 100, 48, 50, 54, 92, 104, 105, 108, 109 |
| Pemilik kewenangan | [111 · Evaluasi pilot terbatas](issues/111-pilot.md) | 11 | P0 | Tunggu 110 |
| Pemilik kewenangan | [112 · Bandingkan satu periode payroll](issues/112-parallel.md) | 11 | P0 | Tunggu 95, 111 |
| Pemilik kewenangan | [113 · Bandingkan satu periode penagihan](issues/113-parallelbill.md) | 11 | P0 | Tunggu 84, 111 |
| Pemilik kewenangan | [114 · Putuskan kelulusan per modul](issues/114-release.md) | 12 | P0 | Tunggu 111 |
| Pemilik kewenangan | [93 · Versikan struktur penggajian](issues/93-rates.md) | 9 | P2 | Tunggu 92, 03 |
| Pemilik kewenangan | [97 · Rekonsiliasi ekspor pembayaran](issues/97-payment.md) | 9 | P3 | Tunggu 95 |
| Shifts | [61 · Pantau pelaksanaan Cleaning per area](issues/61-clean.md) | 6 | P1 | Tunggu 54 |
| Shifts | [62 · Tutup siklus inspeksi](issues/62-inspect.md) | 6 | P1 | Tunggu 61 |
| Shifts | [70 · Pisahkan akun PIC dari karyawan](issues/70-pic.md) | 7 | P1 | Tunggu 69 |
| Shifts | [73 · Buka portal agregat bertahap](issues/73-portal.md) | 7 | P1 | Tunggu 70, 72 |
| Shifts | [81 · Sediakan pengaduan dan evaluasi mandiri](issues/81-feedback.md) | 7 | P1 | Tunggu 73, 77 |
| Shifts | [63 · Pantau bahan dan peralatan](issues/63-material.md) | 6 | P2 | Tunggu 61 |
| Shifts | [80 · Kelola permintaan layanan](issues/80-request.md) | 7 | P2 | Tunggu 73 |
| Shifts | [86 · Kelola keberatan dan tampilan tagihan](issues/86-dispute.md) | 7 | P2 | Tunggu 82, 85 |
| Signals | [47 · Tunjukkan kesegaran tiap bagian](issues/47-dash.md) | 5 | P0 | Implementasi lokal |
| Signals | [67 · Selaraskan sumber rekap dan filter](issues/67-report.md) | 8 | P0 | Triage |
| Signals | [48 · Hitung kebutuhan berjalan per slot](issues/48-coverage.md) | 5 | P0 | Tunggu 47 |
| Signals | [49 · Tindak lanjuti masalah operasional](issues/49-case.md) | 5 | P0 | Tunggu 47 |
| Signals | [50 · Kirim notifikasi penting](issues/50-notify.md) | 5 | P0 | Tunggu 49 |
| Signals | [54 · Batasi dashboard per layanan](issues/54-service.md) | 6 | P0 | Tunggu 47 |
| Signals | [68 · Pisahkan penguncian periode](issues/68-period.md) | 8 | P0 | Tunggu 67 |
| Signals | [87 · Verifikasi ekspor resmi](issues/87-export.md) | 8 | P0 | Tunggu 67 |
| Signals | [92 · Terbitkan rekap siap payroll](issues/92-payready.md) | 8 | P0 | Tunggu 68, 87 |
| Signals | [52 · Petakan status lokasi](issues/52-map.md) | 5 | P1 | Tunggu 48 |
| Signals | [53 · Siapkan ringkasan per shift](issues/53-digest.md) | 5 | P1 | Tunggu 48, 50 |
| Signals | [77 · Satukan pengaduan lintas layanan](issues/77-complaint.md) | 6 | P1 | Tunggu 49, 69 |
| Signals | [78 · Rekonsiliasi SLA berbasis kontrak](issues/78-sla.md) | 7 | P1 | Tunggu 69, 48 |
| Signals | [82 · Terbitkan dokumen dan konfirmasi klien](issues/82-documents.md) | 7 | P1 | Tunggu 73, 68 |
| Signals | [91 · Verifikasi rekap berfoto ADR 0026](issues/91-photo.md) | 8 | P1 | Tunggu 87, 68, 10 |
| Signals | [51 · Atur kanal eksternal](issues/51-channel.md) | 5 | P2 | Tunggu 50 |
| Signals | [76 · Hitung nilai performa lokasi](issues/76-score.md) | 6 | P2 | Tunggu 54 |
| Signals | [79 · Tampilkan risiko SLA](issues/79-forecast.md) | 7 | P2 | Tunggu 78 |
| Signals | [90 · Jadwalkan distribusi laporan](issues/90-scheduled.md) | 8 | P2 | Tunggu 87, 89 |
| Signals | [98 · Rekonsiliasi piutang](issues/98-receivable.md) | 9 | P2 | Tunggu 86 |
| Signals | [99 · Hitung margin per kontrak](issues/99-margin.md) | 13 | P3 | Tunggu 98, 95 |
