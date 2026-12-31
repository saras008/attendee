# Register risiko dan eskalasi

Respons awal berarti penanggung jawab mengakui laporan, menilai dampak dan memulai tindakan. Ukur dari deteksi atau laporan pertama. Catat waktu lokal beserta zona dan keputusan pengendalian. Target ini belum membuktikan ketersediaan tim piket.

| Tingkat | Dampak | Respons awal | Koordinator |
|---|---|---|---|
| SEV-1 | Bukti hilang, akses lintas organisasi, absensi lumpuh | 15 menit | Piket teknis dan keamanan |
| SEV-2 | Lokasi gagal absensi atau antrean luas terhambat | 1 jam | Piket teknis dan operasional |
| SEV-3 | Gangguan dengan alternatif kerja | 1 hari kerja | Tim produk |
| SEV-4 | Tampilan atau kenyamanan | 3 hari kerja | Dukungan |

## Risiko yang harus diperiksa

| Risiko dan pemicu | Tindakan awal | Bukti untuk melanjutkan | Pemilik dan tiket |
|---|---|---|---|
| Registrasi produksi ditolak | Tahan pilot dan periksa konfigurasi klien/server | Aktivasi terbatas diuji tanpa membuka pendaftaran global | Backend 02 |
| Persetujuan atau retensi biometrik belum lengkap | Pertahankan pembatasan | Hasil validasi, penghapusan dan persetujuan | Privasi 29 |
| Akses data organisasi lain | Bekukan akses terdampak dan simpan jejak audit | Analisis dampak dan pengujian ulang T18 | Keamanan 20 |
| ID hilang setelah pemulihan | Tahan penulisan terdampak, cocokkan bukti independen | T20 dan rekonsiliasi bersih | DBA 26, 30 |
| Antrean terhenti atau HP penuh | Lindungi bukti, pulihkan ruang aman dan coba ulang | T04–T07 dan T12 | Android 03, 09 |
| SOS terlambat atau operator tidak tersedia | Jalankan jalur telepon yang disahkan lokasi | Uji operator dan waktu tampil setelah penerimaan | Operasional 07 |
| Lonjakan pergantian shift | Hentikan perluasan, kurangi pekerjaan nonkritis | Uji ulang profil beban dan antrean | SRE 24, 38 |
| Crash setelah upgrade | Hentikan distribusi, pertahankan API kompatibel | T16 dan pengukuran build perbaikan | Release 10, 37 |
| Telemetri hilang atau sensitif | Matikan aliran bermasalah, tandai metrik belum terbukti | Pemeriksaan muatan bersih dan rekonsiliasi | Privasi 11, 32 |
| Kehadiran darurat menggandakan payroll | Tahan penilaian terdampak sampai cocok | Satu penugasan, bukti dan persetujuan independen | HR 04 |

## Prosedur insiden

Catat ID, tingkat, waktu dan cakupan. Hubungi piket yang disahkan sebelum pilot. Jika tidak ada respons dalam target, eskalasi ke penanggung jawab fungsi dan pemilik produk. Gabungkan notifikasi gangguan sama. Ambang teknis Q57 memicu pemeriksaan, sedangkan dampak menentukan SEV. Dokumentasikan mitigasi, hasil uji ulang, pihak pemberi izin melanjutkan dan tindak lanjut. Jangan sertakan data pribadi dalam laporan umum.
