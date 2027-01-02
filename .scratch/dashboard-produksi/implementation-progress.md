# Pelacak implementasi

[Evaluasi penutupan Fase 6 dan 7](fase-7/evaluasi-6-7.md)

[Gelombang 4 · Bukti dan batas pengamanan Compose](readiness/w4-compose.md)

Status triage menunjukkan kesiapan spesifikasi. Kolom bukti tetap terbuka sampai hasil uji dilampirkan. Prioritas P0 mengikuti lingkup modul. Tanda — pada dependensi berarti tidak ada prasyarat tiket.

[Pembagian agen](pembagian-agen.md) · [Antrean berdasarkan dependensi](antrean-agen.md)

| Tiket | Fase | Prioritas | Triage | Implementasi | Rilis | Bukti |
|---|---|---|---|---|---|---|
| [01 · Validasi inventaris dan tiket lama](issues/01-audit.md) | 0 | P0 | ready-for-agent | Audit selesai | Ditahan | [Uji ulang](audit-01/verifikasi.md) |
| [02 · Uji batas akses gabungan](issues/02-scope.md) | 1 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 02](fase-1/akses.md) |
| [03 · Tambahkan profil kewenangan baru](issues/03-roles.md) | 2 | P1 | ready-for-human | Usulan v1 belum disahkan | Ditahan | [Matriks](fase-2/matriks-03.md) |
| [04 · Buktikan isolasi baris PostgreSQL](issues/04-rls.md) | 1 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 04](fase-1/rls.md) |
| [05 · Perluas RLS per kelompok data](issues/05-rlswave.md) | 1 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 05](fase-1/gelombang-rls.md) |
| [06 · Pastikan autentikasi dan sesi aman](issues/06-auth.md) | 1 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 06](fase-1/sesi.md) |
| [07 · Satukan pusat keamanan](issues/07-security.md) | 1 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 07](fase-1/pusat-keamanan.md) |
| [08 · Pisahkan pengaju dan penyetuju](issues/08-dual.md) | 1 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 08](fase-1/persetujuan.md) |
| [09 · Telusuri tindakan sensitif](issues/09-logs.md) | 1 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 09](fase-1/audit-sensitif.md) |
| [10 · Tetapkan retensi per kategori](issues/10-privacy.md) | 1 | P0 | ready-for-human | Draf siap ditinjau | Ditahan | [Bukti 10](fase-1/retensi.md) |
| [11 · Verifikasi pembersihan data](issues/11-prune.md) | 1 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 11](fase-1/pembersihan.md) |
| [12 · Kelola permintaan privasi](issues/12-requests.md) | 1 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 12](fase-1/permintaan-privasi.md) |
| [13 · Pastikan jalur perangkat pilot](issues/13-device.md) | 1 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 13](fase-1/perangkat-pilot.md) |
| [14 · Validasi sebelum aktivasi biometrik](issues/14-bio.md) | 1 | P0 | ready-for-human | Teknis lokal lulus, validasi lapangan terbuka | Ditahan | [Bukti 14](fase-1/biometrik.md) |
| [15 · Satukan desain dan navigasi](issues/15-nav.md) | 2 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 15](fase-2/ruang-kerja.md) |
| [16 · Seragamkan tabel dan kondisi halaman](issues/16-table.md) | 2 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 16](fase-2/ruang-kerja.md) |
| [17 · Simpan preferensi dashboard](issues/17-prefs.md) | 2 | P2 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 17](fase-2/ruang-kerja.md) |
| [18 · Pisahkan struktur dan pengawasan](issues/18-org.md) | 2 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 18](fase-2/struktur-impor-kompetensi.md) |
| [19 · Jaga identitas dan status karyawan](issues/19-people.md) | 2 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 19](fase-2/identitas.md) |
| [20 · Samakan validasi akun](issues/20-account.md) | 2 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 20](fase-2/akun.md) |
| [21 · Impor karyawan dengan pratinjau](issues/21-import.md) | 2 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 21](fase-2/struktur-impor-kompetensi.md) |
| [22 · Versikan penempatan dan mutasi](issues/22-placement.md) | 2 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 22](fase-2/penempatan.md) |
| [23 · Kelola kompetensi dan kedaluwarsa](issues/23-skill.md) | 2 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 23](fase-2/struktur-impor-kompetensi.md) |
| [24 · Batasi pelimpahan sementara](issues/24-delegate.md) | 2 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 24](fase-2/ruang-kerja.md) |
| [25 · Tinjau akses efektif](issues/25-access.md) | 2 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 25](fase-2/siklus-akses.md) |
| [26 · Verifikasi kesiapan bekerja](issues/26-join.md) | 2 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 26](fase-2/siklus-akses.md) |
| [27 · Cabut akses pada waktu berhenti](issues/27-exit.md) | 2 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 27](fase-2/siklus-akses.md) |
| [28 · Selaraskan catatan per penugasan](issues/28-attendance.md) | 3 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 28](fase-3/gelombang-28-36.md) |
| [29 · Validasi kebijakan efektif](issues/29-policy.md) | 3 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 29](fase-3/gelombang-28-36.md) |
| [30 · Lengkapi tampilan Kehadiran](issues/30-detail.md) | 3 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 30](fase-3/gelombang-28-36.md) |
| [31 · Prioritaskan pengecualian](issues/31-exception.md) | 3 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 31](fase-3/gelombang-31-37.md) |
| [32 · Tinjau dan koreksi di web](issues/32-review.md) | 3 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 32](fase-3/gelombang-31-37.md) |
| [33 · Proses gangguan bersama](issues/33-bulk.md) | 3 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 33](fase-3/gelombang-31-37.md) |
| [34 · Pulihkan sinkronisasi absensi](issues/34-sync.md) | 3 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 34](fase-3/gelombang-28-36.md) |
| [35 · Terima klarifikasi personel](issues/35-clarify.md) | 3 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 35](fase-3/gelombang-31-37.md) |
| [36 · Validasi izin dan cuti lintas periode](issues/36-leave.md) | 3 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 36](fase-3/gelombang-28-36.md) |
| [37 · Pisahkan penghambat penutupan](issues/37-reconcile.md) | 3 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 37](fase-3/gelombang-31-37.md) |
| [38 · Amankan matriks dan publikasi](issues/38-matrix.md) | 4 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 38](fase-4/matriks-38-41.md) |
| [39 · Sunting kalender draf](issues/39-calendar.md) | 4 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 39](fase-4/matriks-38-41.md) |
| [40 · Validasi rotasi dan jendela tugas](issues/40-rotation.md) | 4 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 40](fase-4/matriks-38-41.md) |
| [41 · Simulasikan penjadwalan otomatis](issues/41-auto.md) | 4 | P2 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 41](fase-4/matriks-38-41.md) |
| [42 · Kendalikan publikasi kurang personel](issues/42-publish.md) | 4 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 42](fase-4/operasional-42-46.md) |
| [43 · Bedakan BKO pengganti dan tambahan](issues/43-bko.md) | 4 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 43](fase-4/operasional-42-46.md) |
| [44 · Catat pergantian tengah shift](issues/44-handover.md) | 4 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 44](fase-4/operasional-42-46.md) |
| [45 · Kelola tukar shift mobile](issues/45-swap.md) | 4 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 45](fase-4/operasional-42-46.md) |
| [46 · Pisahkan realisasi dan keputusan lembur](issues/46-overtime.md) | 4 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 46](fase-4/operasional-42-46.md) |
| [47 · Tunjukkan kesegaran tiap bagian](issues/47-dash.md) | 5 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 47](fase-5/ringkasan-47-48.md) |
| [48 · Hitung kebutuhan berjalan per slot](issues/48-coverage.md) | 5 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 48](fase-5/ringkasan-47-48.md) |
| [49 · Tindak lanjuti masalah operasional](issues/49-case.md) | 5 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 49](fase-5/49-case.md) |
| [50 · Kirim notifikasi penting](issues/50-notify.md) | 5 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 50](fase-5/notifikasi-50-51.md) |
| [51 · Atur kanal eksternal](issues/51-channel.md) | 5 | P2 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 51](fase-5/notifikasi-50-51.md) |
| [52 · Petakan status lokasi](issues/52-map.md) | 5 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 52](fase-5/peta-ringkasan-52-53.md) |
| [53 · Siapkan ringkasan per shift](issues/53-digest.md) | 5 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 53](fase-5/peta-ringkasan-52-53.md) |
| [54 · Batasi dashboard per layanan](issues/54-service.md) | 6 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 54](fase-6/layanan-kinerja.md) |
| [55 · Pantau kehadiran di pos](issues/55-post.md) | 6 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 55](fase-6/security-55-60.md) |
| [56 · Verifikasi patroli per putaran](issues/56-patrol.md) | 6 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 56](fase-6/security-55-60.md) |
| [57 · Serahkan pos dan buku mutasi](issues/57-book.md) | 6 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 57](fase-6/security-55-60.md) |
| [58 · Kelola kunjungan lokasi](issues/58-guest.md) | 6 | P2 | ready-for-agent | Lulus lokal, persetujuan retensi 10 tertunda | Ditahan | [Bukti 58](fase-7/verifikasi-74.md) |
| [59 · Terbitkan laporan insiden](issues/59-incident.md) | 6 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 59](fase-6/security-55-60.md) |
| [60 · Verifikasi SOS hingga respons](issues/60-sos.md) | 6 | P0 | ready-for-agent | Rotasi SOS lulus lokal, SLA lapangan tertunda | Ditahan | [Bukti 60](fase-7/verifikasi-74.md) |
| [61 · Pantau pelaksanaan Cleaning per area](issues/61-clean.md) | 6 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 61](fase-6/cleaning-61-64.md) |
| [62 · Tutup siklus inspeksi](issues/62-inspect.md) | 6 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 62](fase-6/cleaning-61-64.md) |
| [63 · Pantau bahan dan peralatan](issues/63-material.md) | 6 | P2 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 63](fase-6/cleaning-61-64.md) |
| [64 · Verifikasi QR dan bukti area](issues/64-qr.md) | 6 | P1 | ready-for-agent | Lulus lokal, kamera dan luring menunggu perangkat | Ditahan | [Bukti 64](fase-7/verifikasi-74.md) |
| [65 · Pisahkan mode Driver dan kapasitas](issues/65-driver.md) | 6 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 65](fase-6/driver-pengaduan.md) |
| [66 · Verifikasi hari kerja Driver](issues/66-duty.md) | 6 | P0 | ready-for-human | Lulus simulasi, perangkat fisik tertunda | Ditahan | [Bukti 66](fase-7/evaluasi-6-7.md) |
| [67 · Selaraskan sumber rekap dan filter](issues/67-report.md) | 8 | P0 | ready-for-agent | Lulus lokal, rekonsiliasi arsip lama diperlukan | Ditahan | [Bukti 67](fase-7/historis-67.md) |
| [68 · Pisahkan penguncian periode](issues/68-period.md) | 8 | P0 | ready-for-agent | Lulus lokal, prasyarat 67 diuji | Ditahan | [Bukti 68](fase-7/periode-68.md) |
| [69 · Pertahankan kontrak dan tanggal efektif](issues/69-contract.md) | 7 | P0 | ready-for-agent | Lulus lokal, kewenangan komersial perlu pengesahan | Ditahan | [Bukti 69](fase-7/kontrak-69-77.md) |
| [70 · Pisahkan akun PIC dari karyawan](issues/70-pic.md) | 7 | P1 | ready-for-agent | Lulus lokal, penerimaan PIC tertunda | Ditahan | [Bukti 70](fase-7/pic-70.md) |
| [71 · Pisahkan aktivasi fitur produksi](issues/71-flags.md) | 7 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 71](readiness/71.md) |
| [72 · Kelola akhir kontrak](issues/72-renew.md) | 7 | P1 | ready-for-agent | Lulus lokal, pengiriman nyata tertunda | Ditahan | [Bukti 72](fase-7/akhir-72.md) |
| [73 · Buka portal agregat bertahap](issues/73-portal.md) | 7 | P1 | ready-for-agent | Lulus lokal, 70 dan 72 diuji | Ditahan | [Bukti 73](fase-7/portal-73.md) |
| [74 · Verifikasi kelulusan Driver outsourcing](issues/74-drivergate.md) | 6 | P0 | ready-for-human | P0 lokal parsial, menunggu 66 dan penerimaan lapangan | Ditahan | [Bukti 74](fase-7/evaluasi-6-7.md) |
| [75 · Ukur hasil Manpower terverifikasi](issues/75-manpower.md) | 6 | P1 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 75](fase-6/layanan-kinerja.md) |
| [76 · Hitung nilai performa lokasi](issues/76-score.md) | 6 | P2 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 76](fase-6/layanan-kinerja.md) |
| [77 · Satukan pengaduan lintas layanan](issues/77-complaint.md) | 6 | P1 | ready-for-agent | Lulus lokal, akses hanya saat kontrak aktif | Ditahan | [Bukti 77](fase-7/kontrak-69-77.md) |
| [78 · Rekonsiliasi SLA berbasis kontrak](issues/78-sla.md) | 7 | P1 | needs-triage | Belum dinilai | Belum disahkan | — |
| [79 · Tampilkan risiko SLA](issues/79-forecast.md) | 7 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [80 · Kelola permintaan layanan](issues/80-request.md) | 7 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [81 · Sediakan pengaduan dan evaluasi mandiri](issues/81-feedback.md) | 7 | P1 | needs-triage | Belum dinilai | Belum disahkan | — |
| [82 · Terbitkan dokumen dan konfirmasi klien](issues/82-documents.md) | 7 | P1 | needs-triage | Belum dinilai | Belum disahkan | — |
| [83 · Ganti asumsi hari kerja Billing](issues/83-billbase.md) | 9 | P0 | ready-for-agent | Belum dinilai | Belum disahkan | — |
| [84 · Simulasikan draf tagihan](issues/84-billing.md) | 9 | P1 | needs-triage | Belum dinilai | Belum disahkan | — |
| [85 · Sahkan dan terbitkan tagihan](issues/85-invoice.md) | 9 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [86 · Kelola keberatan dan tampilan tagihan](issues/86-dispute.md) | 7 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [87 · Verifikasi ekspor resmi](issues/87-export.md) | 8 | P0 | needs-triage | Belum dinilai | Belum disahkan | — |
| [88 · Isolasi lingkungan dan konfigurasi](issues/88-env.md) | 1 | P0 | ready-for-agent | Lulus lokal | Ditahan | [Bukti 88](fase-1/lingkungan.md) |
| [89 · Isolasi antrean prioritas](issues/89-worker.md) | 10 | P0 | ready-for-agent | Verifikasi lokal sebagian | Ditahan | [Bukti 89](readiness/89-104.md) |
| [90 · Jadwalkan distribusi laporan](issues/90-scheduled.md) | 8 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [91 · Verifikasi rekap berfoto ADR 0026](issues/91-photo.md) | 8 | P1 | needs-triage | Belum dinilai | Belum disahkan | — |
| [92 · Terbitkan rekap siap payroll](issues/92-payready.md) | 8 | P0 | needs-triage | Belum dinilai | Belum disahkan | — |
| [93 · Versikan struktur penggajian](issues/93-rates.md) | 9 | P2 | ready-for-human | Belum dinilai | Belum disahkan | — |
| [94 · Simulasikan nominal dan kompensasi BKO](issues/94-paycalc.md) | 9 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [95 · Sahkan payroll secara independen](issues/95-paylock.md) | 9 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [96 · Sediakan slip mobile pribadi](issues/96-payslip.md) | 9 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [97 · Rekonsiliasi ekspor pembayaran](issues/97-payment.md) | 9 | P3 | ready-for-human | Belum dinilai | Belum disahkan | — |
| [98 · Rekonsiliasi piutang](issues/98-receivable.md) | 9 | P2 | needs-triage | Belum dinilai | Belum disahkan | — |
| [99 · Hitung margin per kontrak](issues/99-margin.md) | 13 | P3 | needs-triage | Belum dinilai | Belum disahkan | — |
| [100 · Periksa konfigurasi rilis](issues/100-hard.md) | 1 | P0 | ready-for-agent | Temuan pemindaian terbuka | Ditahan | [Gelombang 3](readiness/w3-100.md) |
| [101 · Pantau dependensi dan peringatan](issues/101-metrics.md) | 10 | P0 | ready-for-human | Penerimaan eksternal belum diuji | Ditahan | [Gelombang 3](readiness/w3-101-107-108.md) |
| [102 · Buktikan pencadangan menyeluruh](issues/102-backup.md) | 10 | P0 | ready-for-human | Menunggu bukti luar host | Ditahan | [Gelombang 3](readiness/w3-102-103.md) |
| [103 · Simulasikan pemulihan terisolasi](issues/103-restore.md) | 10 | P0 | ready-for-human | Verifikasi lokal sebagian | Ditahan | [Gelombang 3](readiness/w3-102-103.md) |
| [104 · Latih gangguan dan pemeliharaan](issues/104-fail.md) | 10 | P0 | ready-for-human | Verifikasi lokal sebagian | Ditahan | [Bukti 104](readiness/89-104.md) |
| [105 · Perluas uji beban dan lonjakan](issues/105-load.md) | 10 | P0 | ready-for-agent | P95 7 serentak lulus, [p95 native belum lulus, staging belum diukur](readiness/w12-capacity.md) | Ditahan | [Bukti 105](readiness/101-105-109.md) · [Uji campuran](readiness/w7-105-106.md) |
| [106 · Optimalkan query dan cache terukur](issues/106-perf.md) | 10 | P1 | ready-for-agent | P95 7 serentak lulus, [p95 native belum lulus, staging belum diukur](readiness/w12-capacity.md) | Ditahan | [Gelombang 3](readiness/w3-106.md) · [Uji campuran](readiness/w7-105-106.md) |
| [107 · Otomatiskan pemeriksaan rilis](issues/107-pipeline.md) | 10 | P0 | ready-for-agent | Menunggu CI hosted | Ditahan | [Gelombang 3](readiness/w3-101-107-108.md) |
| [108 · Latih rollback versi](issues/108-rollback.md) | 10 | P0 | ready-for-human | Menunggu verifikasi perangkat | Ditahan | [Gelombang 3](readiness/w3-101-107-108.md) |
| [109 · Ukur ketersediaan layanan](issues/109-slo.md) | 10 | P0 | ready-for-human | Verifikasi lokal sebagian | Ditahan | [Bukti 109](readiness/101-105-109.md) |
| [110 · Verifikasi UAT per peran](issues/110-uat.md) | 11 | P0 | ready-for-human | Belum dinilai | Belum disahkan | — |
| [111 · Evaluasi pilot terbatas](issues/111-pilot.md) | 11 | P0 | ready-for-human | Belum dinilai | Belum disahkan | — |
| [112 · Bandingkan satu periode payroll](issues/112-parallel.md) | 11 | P0 | ready-for-human | Belum dinilai | Belum disahkan | — |
| [113 · Bandingkan satu periode penagihan](issues/113-parallelbill.md) | 11 | P0 | ready-for-human | Belum dinilai | Belum disahkan | — |
| [114 · Putuskan kelulusan per modul](issues/114-release.md) | 12 | P0 | ready-for-human | Belum dinilai | Belum disahkan | — |
