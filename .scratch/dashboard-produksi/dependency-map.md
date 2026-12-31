# Peta dependensi

Nomor mengikuti urutan dependensi, bukan tenggat. Setiap baris menunjukkan prasyarat langsung. Gunakan gerbang tambahan di [checklist](production-checklist.md) sesuai layanan yang diaktifkan.

| Tiket | Prasyarat | Membuka |
|---|---|---|
| [01 · Validasi inventaris dan tiket lama](issues/01-audit.md) | — | [02](issues/02-scope.md), [88](issues/88-env.md), [110](issues/110-uat.md) |
| [02 · Uji batas akses gabungan](issues/02-scope.md) | [01](issues/01-audit.md) | [03](issues/03-roles.md), [04](issues/04-rls.md), [06](issues/06-auth.md), [09](issues/09-logs.md), [15](issues/15-nav.md), [18](issues/18-org.md), [19](issues/19-people.md), [24](issues/24-delegate.md), [47](issues/47-dash.md), [54](issues/54-service.md), [67](issues/67-report.md), [69](issues/69-contract.md), [71](issues/71-flags.md) |
| [03 · Tambahkan profil kewenangan baru](issues/03-roles.md) | [02](issues/02-scope.md) | [84](issues/84-billing.md), [93](issues/93-rates.md) |
| [04 · Buktikan isolasi baris PostgreSQL](issues/04-rls.md) | [02](issues/02-scope.md) | [05](issues/05-rlswave.md) |
| [05 · Perluas RLS per kelompok data](issues/05-rlswave.md) | [04](issues/04-rls.md) | — |
| [06 · Pastikan autentikasi dan sesi aman](issues/06-auth.md) | [02](issues/02-scope.md) | [07](issues/07-security.md), [08](issues/08-dual.md), [13](issues/13-device.md), [20](issues/20-account.md), [70](issues/70-pic.md), [100](issues/100-hard.md) |
| [07 · Satukan pusat keamanan](issues/07-security.md) | [06](issues/06-auth.md) | — |
| [08 · Pisahkan pengaju dan penyetuju](issues/08-dual.md) | [06](issues/06-auth.md) | [32](issues/32-review.md), [43](issues/43-bko.md), [68](issues/68-period.md), [85](issues/85-invoice.md), [95](issues/95-paylock.md), [103](issues/103-restore.md) |
| [09 · Telusuri tindakan sensitif](issues/09-logs.md) | [02](issues/02-scope.md) | [10](issues/10-privacy.md), [24](issues/24-delegate.md), [27](issues/27-exit.md), [87](issues/87-export.md), [101](issues/101-metrics.md) |
| [10 · Tetapkan retensi per kategori](issues/10-privacy.md) | [09](issues/09-logs.md) | [11](issues/11-prune.md), [12](issues/12-requests.md), [58](issues/58-guest.md), [91](issues/91-photo.md), [102](issues/102-backup.md) |
| [11 · Verifikasi pembersihan data](issues/11-prune.md) | [10](issues/10-privacy.md) | [14](issues/14-bio.md), [110](issues/110-uat.md) |
| [12 · Kelola permintaan privasi](issues/12-requests.md) | [10](issues/10-privacy.md) | — |
| [13 · Pastikan jalur perangkat pilot](issues/13-device.md) | [06](issues/06-auth.md) | [14](issues/14-bio.md), [26](issues/26-join.md), [34](issues/34-sync.md) |
| [14 · Validasi sebelum aktivasi biometrik](issues/14-bio.md) | [13](issues/13-device.md), [11](issues/11-prune.md) | — |
| [15 · Satukan desain dan navigasi](issues/15-nav.md) | [02](issues/02-scope.md) | [16](issues/16-table.md) |
| [16 · Seragamkan tabel dan kondisi halaman](issues/16-table.md) | [15](issues/15-nav.md) | [17](issues/17-prefs.md), [30](issues/30-detail.md), [39](issues/39-calendar.md) |
| [17 · Simpan preferensi dashboard](issues/17-prefs.md) | [16](issues/16-table.md) | — |
| [18 · Pisahkan struktur dan pengawasan](issues/18-org.md) | [02](issues/02-scope.md) | — |
| [19 · Jaga identitas dan status karyawan](issues/19-people.md) | [02](issues/02-scope.md) | [20](issues/20-account.md), [21](issues/21-import.md), [22](issues/22-placement.md), [23](issues/23-skill.md) |
| [20 · Samakan validasi akun](issues/20-account.md) | [19](issues/19-people.md), [06](issues/06-auth.md) | [25](issues/25-access.md), [26](issues/26-join.md), [27](issues/27-exit.md), [110](issues/110-uat.md) |
| [21 · Impor karyawan dengan pratinjau](issues/21-import.md) | [19](issues/19-people.md) | — |
| [22 · Versikan penempatan dan mutasi](issues/22-placement.md) | [19](issues/19-people.md) | [25](issues/25-access.md), [26](issues/26-join.md), [27](issues/27-exit.md), [28](issues/28-attendance.md), [38](issues/38-matrix.md), [65](issues/65-driver.md) |
| [23 · Kelola kompetensi dan kedaluwarsa](issues/23-skill.md) | [19](issues/19-people.md) | [40](issues/40-rotation.md), [65](issues/65-driver.md) |
| [24 · Batasi pelimpahan sementara](issues/24-delegate.md) | [02](issues/02-scope.md), [09](issues/09-logs.md) | — |
| [25 · Tinjau akses efektif](issues/25-access.md) | [20](issues/20-account.md), [22](issues/22-placement.md) | [110](issues/110-uat.md) |
| [26 · Verifikasi kesiapan bekerja](issues/26-join.md) | [20](issues/20-account.md), [22](issues/22-placement.md), [13](issues/13-device.md) | — |
| [27 · Cabut akses pada waktu berhenti](issues/27-exit.md) | [20](issues/20-account.md), [22](issues/22-placement.md), [09](issues/09-logs.md) | [110](issues/110-uat.md) |
| [28 · Selaraskan catatan per penugasan](issues/28-attendance.md) | [22](issues/22-placement.md) | [29](issues/29-policy.md), [30](issues/30-detail.md), [34](issues/34-sync.md), [36](issues/36-leave.md), [38](issues/38-matrix.md), [46](issues/46-overtime.md), [47](issues/47-dash.md), [67](issues/67-report.md) |
| [29 · Validasi kebijakan efektif](issues/29-policy.md) | [28](issues/28-attendance.md) | [31](issues/31-exception.md), [32](issues/32-review.md) |
| [30 · Lengkapi tampilan Kehadiran](issues/30-detail.md) | [28](issues/28-attendance.md), [16](issues/16-table.md) | — |
| [31 · Prioritaskan pengecualian](issues/31-exception.md) | [29](issues/29-policy.md) | — |
| [32 · Tinjau dan koreksi di web](issues/32-review.md) | [29](issues/29-policy.md), [08](issues/08-dual.md) | [33](issues/33-bulk.md), [35](issues/35-clarify.md), [37](issues/37-reconcile.md) |
| [33 · Proses gangguan bersama](issues/33-bulk.md) | [32](issues/32-review.md) | — |
| [34 · Pulihkan sinkronisasi absensi](issues/34-sync.md) | [13](issues/13-device.md), [28](issues/28-attendance.md) | [37](issues/37-reconcile.md), [64](issues/64-qr.md), [104](issues/104-fail.md), [105](issues/105-load.md) |
| [35 · Terima klarifikasi personel](issues/35-clarify.md) | [32](issues/32-review.md) | — |
| [36 · Validasi izin dan cuti lintas periode](issues/36-leave.md) | [28](issues/28-attendance.md) | [37](issues/37-reconcile.md) |
| [37 · Pisahkan penghambat penutupan](issues/37-reconcile.md) | [32](issues/32-review.md), [34](issues/34-sync.md), [36](issues/36-leave.md) | [68](issues/68-period.md) |
| [38 · Amankan matriks dan publikasi](issues/38-matrix.md) | [22](issues/22-placement.md), [28](issues/28-attendance.md) | [39](issues/39-calendar.md), [40](issues/40-rotation.md), [42](issues/42-publish.md), [61](issues/61-clean.md) |
| [39 · Sunting kalender draf](issues/39-calendar.md) | [38](issues/38-matrix.md), [16](issues/16-table.md) | — |
| [40 · Validasi rotasi dan jendela tugas](issues/40-rotation.md) | [38](issues/38-matrix.md), [23](issues/23-skill.md) | [41](issues/41-auto.md) |
| [41 · Simulasikan penjadwalan otomatis](issues/41-auto.md) | [40](issues/40-rotation.md) | — |
| [42 · Kendalikan publikasi kurang personel](issues/42-publish.md) | [38](issues/38-matrix.md) | [43](issues/43-bko.md), [45](issues/45-swap.md), [49](issues/49-case.md) |
| [43 · Bedakan BKO pengganti dan tambahan](issues/43-bko.md) | [42](issues/42-publish.md), [08](issues/08-dual.md) | [44](issues/44-handover.md), [46](issues/46-overtime.md), [48](issues/48-coverage.md), [55](issues/55-post.md), [67](issues/67-report.md), [94](issues/94-paycalc.md) |
| [44 · Catat pergantian tengah shift](issues/44-handover.md) | [43](issues/43-bko.md) | [57](issues/57-book.md), [78](issues/78-sla.md) |
| [45 · Kelola tukar shift mobile](issues/45-swap.md) | [42](issues/42-publish.md) | — |
| [46 · Pisahkan realisasi dan keputusan lembur](issues/46-overtime.md) | [28](issues/28-attendance.md), [43](issues/43-bko.md) | [66](issues/66-duty.md), [92](issues/92-payready.md) |
| [47 · Tunjukkan kesegaran tiap bagian](issues/47-dash.md) | [28](issues/28-attendance.md), [02](issues/02-scope.md) | [48](issues/48-coverage.md), [49](issues/49-case.md), [54](issues/54-service.md) |
| [48 · Hitung kebutuhan berjalan per slot](issues/48-coverage.md) | [47](issues/47-dash.md), [43](issues/43-bko.md) | [52](issues/52-map.md), [53](issues/53-digest.md), [78](issues/78-sla.md), [110](issues/110-uat.md) |
| [49 · Tindak lanjuti masalah operasional](issues/49-case.md) | [47](issues/47-dash.md), [42](issues/42-publish.md) | [50](issues/50-notify.md), [59](issues/59-incident.md), [77](issues/77-complaint.md) |
| [50 · Kirim notifikasi penting](issues/50-notify.md) | [49](issues/49-case.md) | [51](issues/51-channel.md), [53](issues/53-digest.md), [60](issues/60-sos.md), [72](issues/72-renew.md), [110](issues/110-uat.md) |
| [51 · Atur kanal eksternal](issues/51-channel.md) | [50](issues/50-notify.md) | — |
| [52 · Petakan status lokasi](issues/52-map.md) | [48](issues/48-coverage.md) | — |
| [53 · Siapkan ringkasan per shift](issues/53-digest.md) | [48](issues/48-coverage.md), [50](issues/50-notify.md) | — |
| [54 · Batasi dashboard per layanan](issues/54-service.md) | [02](issues/02-scope.md), [47](issues/47-dash.md) | [55](issues/55-post.md), [59](issues/59-incident.md), [60](issues/60-sos.md), [61](issues/61-clean.md), [65](issues/65-driver.md), [75](issues/75-manpower.md), [76](issues/76-score.md), [110](issues/110-uat.md) |
| [55 · Pantau kehadiran di pos](issues/55-post.md) | [54](issues/54-service.md), [43](issues/43-bko.md) | [56](issues/56-patrol.md), [57](issues/57-book.md), [58](issues/58-guest.md) |
| [56 · Verifikasi patroli per putaran](issues/56-patrol.md) | [55](issues/55-post.md) | — |
| [57 · Serahkan pos dan buku mutasi](issues/57-book.md) | [44](issues/44-handover.md), [55](issues/55-post.md) | — |
| [58 · Kelola kunjungan lokasi](issues/58-guest.md) | [55](issues/55-post.md), [10](issues/10-privacy.md) | — |
| [59 · Terbitkan laporan insiden](issues/59-incident.md) | [49](issues/49-case.md), [54](issues/54-service.md) | — |
| [60 · Verifikasi SOS hingga respons](issues/60-sos.md) | [50](issues/50-notify.md), [54](issues/54-service.md) | — |
| [61 · Pantau pelaksanaan Cleaning per area](issues/61-clean.md) | [54](issues/54-service.md), [38](issues/38-matrix.md) | [62](issues/62-inspect.md), [63](issues/63-material.md), [64](issues/64-qr.md) |
| [62 · Tutup siklus inspeksi](issues/62-inspect.md) | [61](issues/61-clean.md) | — |
| [63 · Pantau bahan dan peralatan](issues/63-material.md) | [61](issues/61-clean.md) | — |
| [64 · Verifikasi QR dan bukti area](issues/64-qr.md) | [61](issues/61-clean.md), [34](issues/34-sync.md) | — |
| [65 · Pisahkan mode Driver dan kapasitas](issues/65-driver.md) | [54](issues/54-service.md), [22](issues/22-placement.md), [23](issues/23-skill.md) | [66](issues/66-duty.md) |
| [66 · Verifikasi hari kerja Driver](issues/66-duty.md) | [65](issues/65-driver.md), [46](issues/46-overtime.md) | [74](issues/74-drivergate.md) |
| [67 · Selaraskan sumber rekap dan filter](issues/67-report.md) | [28](issues/28-attendance.md), [43](issues/43-bko.md), [02](issues/02-scope.md) | [68](issues/68-period.md), [83](issues/83-billbase.md), [87](issues/87-export.md) |
| [68 · Pisahkan penguncian periode](issues/68-period.md) | [67](issues/67-report.md), [37](issues/37-reconcile.md), [08](issues/08-dual.md) | [74](issues/74-drivergate.md), [82](issues/82-documents.md), [83](issues/83-billbase.md), [91](issues/91-photo.md), [92](issues/92-payready.md) |
| [69 · Pertahankan kontrak dan tanggal efektif](issues/69-contract.md) | [02](issues/02-scope.md) | [70](issues/70-pic.md), [72](issues/72-renew.md), [77](issues/77-complaint.md), [78](issues/78-sla.md), [83](issues/83-billbase.md) |
| [70 · Pisahkan akun PIC dari karyawan](issues/70-pic.md) | [69](issues/69-contract.md), [06](issues/06-auth.md) | [73](issues/73-portal.md) |
| [71 · Pisahkan aktivasi fitur produksi](issues/71-flags.md) | [02](issues/02-scope.md) | [73](issues/73-portal.md), [110](issues/110-uat.md) |
| [72 · Kelola akhir kontrak](issues/72-renew.md) | [69](issues/69-contract.md), [50](issues/50-notify.md) | [73](issues/73-portal.md) |
| [73 · Buka portal agregat bertahap](issues/73-portal.md) | [70](issues/70-pic.md), [71](issues/71-flags.md), [72](issues/72-renew.md) | [74](issues/74-drivergate.md), [80](issues/80-request.md), [81](issues/81-feedback.md), [82](issues/82-documents.md) |
| [74 · Verifikasi kelulusan Driver outsourcing](issues/74-drivergate.md) | [66](issues/66-duty.md), [68](issues/68-period.md), [73](issues/73-portal.md) | — |
| [75 · Ukur hasil Manpower terverifikasi](issues/75-manpower.md) | [54](issues/54-service.md) | — |
| [76 · Hitung nilai performa lokasi](issues/76-score.md) | [54](issues/54-service.md) | — |
| [77 · Satukan pengaduan lintas layanan](issues/77-complaint.md) | [49](issues/49-case.md), [69](issues/69-contract.md) | [81](issues/81-feedback.md) |
| [78 · Rekonsiliasi SLA berbasis kontrak](issues/78-sla.md) | [69](issues/69-contract.md), [48](issues/48-coverage.md), [44](issues/44-handover.md) | [79](issues/79-forecast.md), [84](issues/84-billing.md) |
| [79 · Tampilkan risiko SLA](issues/79-forecast.md) | [78](issues/78-sla.md) | — |
| [80 · Kelola permintaan layanan](issues/80-request.md) | [73](issues/73-portal.md) | — |
| [81 · Sediakan pengaduan dan evaluasi mandiri](issues/81-feedback.md) | [73](issues/73-portal.md), [77](issues/77-complaint.md) | — |
| [82 · Terbitkan dokumen dan konfirmasi klien](issues/82-documents.md) | [73](issues/73-portal.md), [68](issues/68-period.md) | [86](issues/86-dispute.md) |
| [83 · Ganti asumsi hari kerja Billing](issues/83-billbase.md) | [69](issues/69-contract.md), [67](issues/67-report.md), [68](issues/68-period.md) | [84](issues/84-billing.md) |
| [84 · Simulasikan draf tagihan](issues/84-billing.md) | [83](issues/83-billbase.md), [78](issues/78-sla.md), [03](issues/03-roles.md) | [85](issues/85-invoice.md), [113](issues/113-parallelbill.md) |
| [85 · Sahkan dan terbitkan tagihan](issues/85-invoice.md) | [84](issues/84-billing.md), [08](issues/08-dual.md) | [86](issues/86-dispute.md) |
| [86 · Kelola keberatan dan tampilan tagihan](issues/86-dispute.md) | [82](issues/82-documents.md), [85](issues/85-invoice.md) | [98](issues/98-receivable.md) |
| [87 · Verifikasi ekspor resmi](issues/87-export.md) | [67](issues/67-report.md), [09](issues/09-logs.md) | [90](issues/90-scheduled.md), [91](issues/91-photo.md), [92](issues/92-payready.md) |
| [88 · Isolasi lingkungan dan konfigurasi](issues/88-env.md) | [01](issues/01-audit.md) | [89](issues/89-worker.md), [100](issues/100-hard.md), [101](issues/101-metrics.md), [102](issues/102-backup.md), [105](issues/105-load.md), [107](issues/107-pipeline.md) |
| [89 · Isolasi antrean prioritas](issues/89-worker.md) | [88](issues/88-env.md) | [90](issues/90-scheduled.md), [104](issues/104-fail.md) |
| [90 · Jadwalkan distribusi laporan](issues/90-scheduled.md) | [87](issues/87-export.md), [89](issues/89-worker.md) | — |
| [91 · Verifikasi rekap berfoto ADR 0026](issues/91-photo.md) | [87](issues/87-export.md), [68](issues/68-period.md), [10](issues/10-privacy.md) | — |
| [92 · Terbitkan rekap siap payroll](issues/92-payready.md) | [68](issues/68-period.md), [46](issues/46-overtime.md), [87](issues/87-export.md) | [93](issues/93-rates.md), [110](issues/110-uat.md) |
| [93 · Versikan struktur penggajian](issues/93-rates.md) | [92](issues/92-payready.md), [03](issues/03-roles.md) | [94](issues/94-paycalc.md) |
| [94 · Simulasikan nominal dan kompensasi BKO](issues/94-paycalc.md) | [93](issues/93-rates.md), [43](issues/43-bko.md) | [95](issues/95-paylock.md) |
| [95 · Sahkan payroll secara independen](issues/95-paylock.md) | [94](issues/94-paycalc.md), [08](issues/08-dual.md) | [96](issues/96-payslip.md), [97](issues/97-payment.md), [99](issues/99-margin.md), [112](issues/112-parallel.md) |
| [96 · Sediakan slip mobile pribadi](issues/96-payslip.md) | [95](issues/95-paylock.md) | — |
| [97 · Rekonsiliasi ekspor pembayaran](issues/97-payment.md) | [95](issues/95-paylock.md) | — |
| [98 · Rekonsiliasi piutang](issues/98-receivable.md) | [86](issues/86-dispute.md) | [99](issues/99-margin.md) |
| [99 · Hitung margin per kontrak](issues/99-margin.md) | [98](issues/98-receivable.md), [95](issues/95-paylock.md) | — |
| [100 · Periksa konfigurasi rilis](issues/100-hard.md) | [88](issues/88-env.md), [06](issues/06-auth.md) | [110](issues/110-uat.md) |
| [101 · Pantau dependensi dan peringatan](issues/101-metrics.md) | [88](issues/88-env.md), [09](issues/09-logs.md) | [103](issues/103-restore.md), [104](issues/104-fail.md), [105](issues/105-load.md), [109](issues/109-slo.md) |
| [102 · Buktikan pencadangan menyeluruh](issues/102-backup.md) | [88](issues/88-env.md), [10](issues/10-privacy.md) | [103](issues/103-restore.md) |
| [103 · Simulasikan pemulihan terisolasi](issues/103-restore.md) | [102](issues/102-backup.md), [08](issues/08-dual.md), [101](issues/101-metrics.md) | [108](issues/108-rollback.md) |
| [104 · Latih gangguan dan pemeliharaan](issues/104-fail.md) | [34](issues/34-sync.md), [89](issues/89-worker.md), [101](issues/101-metrics.md) | [110](issues/110-uat.md) |
| [105 · Perluas uji beban dan lonjakan](issues/105-load.md) | [88](issues/88-env.md), [101](issues/101-metrics.md), [34](issues/34-sync.md) | [106](issues/106-perf.md), [110](issues/110-uat.md) |
| [106 · Optimalkan query dan cache terukur](issues/106-perf.md) | [105](issues/105-load.md) | — |
| [107 · Otomatiskan pemeriksaan rilis](issues/107-pipeline.md) | [88](issues/88-env.md) | [108](issues/108-rollback.md) |
| [108 · Latih rollback versi](issues/108-rollback.md) | [107](issues/107-pipeline.md), [103](issues/103-restore.md) | [110](issues/110-uat.md) |
| [109 · Ukur ketersediaan layanan](issues/109-slo.md) | [101](issues/101-metrics.md) | [110](issues/110-uat.md) |
| [110 · Verifikasi UAT per peran](issues/110-uat.md) | [01](issues/01-audit.md), [100](issues/100-hard.md), [20](issues/20-account.md), [27](issues/27-exit.md), [25](issues/25-access.md), [48](issues/48-coverage.md), [50](issues/50-notify.md), [54](issues/54-service.md), [92](issues/92-payready.md), [71](issues/71-flags.md), [11](issues/11-prune.md), [104](issues/104-fail.md), [105](issues/105-load.md), [108](issues/108-rollback.md), [109](issues/109-slo.md) | [111](issues/111-pilot.md) |
| [111 · Evaluasi pilot terbatas](issues/111-pilot.md) | [110](issues/110-uat.md) | [112](issues/112-parallel.md), [113](issues/113-parallelbill.md), [114](issues/114-release.md) |
| [112 · Bandingkan satu periode payroll](issues/112-parallel.md) | [95](issues/95-paylock.md), [111](issues/111-pilot.md) | — |
| [113 · Bandingkan satu periode penagihan](issues/113-parallelbill.md) | [84](issues/84-billing.md), [111](issues/111-pilot.md) | — |
| [114 · Putuskan kelulusan per modul](issues/114-release.md) | [111](issues/111-pilot.md) | — |

## Prasyarat bersyarat

Tiket 110 memuat jalur bersama. Tambahkan seluruh tiket wajib sesuai [checklist](production-checklist.md) pada setiap gelombang dan periksa prasyaratnya secara transitif. Untuk penggunaan nominal payroll dan penagihan, persetujuan 114 masing-masing juga menunggu 112 atau 113. Operasi paralel dapat dilakukan dalam pilot yang disetujui tanpa transaksi nyata.

Saat mengaktifkan layanan baru setelah pilot, ulangi UAT, observasi dan keputusan rilis pada lingkup tambahan. Tiket 74 hanya mengizinkan evaluasi bukti Driver di lingkungan sintetis. Peralihan organisasi merupakan tindakan terpisah.
