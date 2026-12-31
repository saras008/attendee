# 14 · Keputusan aktivasi biometrik

**Ditahan.** Salinan kerja 0bab090, 31 Desember 2026. Pemeriksaan teknis lokal oleh Codex. Belum ada laporan akurasi lapangan, hasil uji serangan penyajian pada perangkat pilot, atau persetujuan tertulis. [Tiket](../issues/14-bio.md) · [Perangkat](perangkat-pilot.md) · [Retensi](retensi.md) · [Register](permintaan-privasi.md)

## Hasil teknis

- [Konfigurasi](../../../app/core/config.py) sebelumnya menerima pengaturan model dan kalibrasi tanpa rujukan laporan. BIOMETRIC_ENABLED tetap false. Pada produksi, aktivasi tanpa BIOMETRIC_RELEASE_REF yang masuk daftar tinjauan menghentikan startup. Daftar kosong. Menambahkan referensi memerlukan perubahan kode yang ditinjau setelah persetujuan. Referensi tidak memverifikasi isi dokumen. Tidak ada perubahan skema atau antarmuka.
- [Pembanding](../../../app/biometrics/services/face_verification.py) kini menolak NaN, tak hingga dan norma tidak valid. [Uji unit](../../../tests/test_biometrics_units.py) memeriksa pasangan vektor sintetis, kalibrasi, gambar gelap, bingkai statis dan deteksi tidak lengkap pada empat tantangan. [Liveness](../../../app/biometrics/services/face_liveness.py) masih berupa heuristik gerakan dan tekstur. Pergeseran absolut belum membuktikan arah kepala dan posisi dua mata belum membuktikan kedipan. Jangan menyatakan deteksi penyajian palsu lulus.
- Kedua checksum SHA-256 lokal cocok dengan [daftar model](../../../models/README.md). ONNX Runtime 1.32.0 CPU memproses tensor nol float32 berukuran 1×3×640×640 dan 1×3×112×112. Seluruh nilai pada 12 keluaran YuNet dan satu keluaran ArcFace terhingga. Tidak ada wajah nyata atau ukuran akurasi dari percobaan ini.
- [Pemilihan templat](../../../app/biometrics/repositories/biometrics.py) kini menolak templat setelah batas usia atau waktu kedaluwarsa eksplisit, termasuk selama penahanan. [Uji privasi](../../../tests/test_biometric_retention.py) mencakup penolakan sesi, perlindungan dari penghapusan manual dan terjadwal, pelepasan, serta pembersihan referensi profil. Pekerjaan terjadwal tetap dilewati saat fitur mati. Rekonsiliasi sisa templat wajib dilakukan secara terpisah berdasarkan keputusan retensi. Persetujuan HR atas pendaftaran tidak membuktikan persetujuan subjek.
- [API](../../../tests/test_biometric_verification_api.py) diuji dengan detektor dan embedding sintetis, termasuk nonce salah, autentikasi, persetujuan HR dan larangan menyetujui diri. [Jalur manual](../../../tests/test_photo_proofs.py) memerlukan sesi yang sesuai, peninjauan supervisor lalu HR. Persetujuan permintaan foto saja tidak membuktikan catatan kehadiran final.
- [Kebijakan](../../../tests/test_policy_runtime.py) yang mewajibkan wajah menolak layanan tidak tersedia. Jangan mengubah kebijakan diam-diam. Sebelum giliran dimulai, pastikan versi alternatif disetujui, berlaku pada lokasi dan tanggal terkait, penyimpanan swafoto siap, serta ada prosedur gangguan bila sesi belum terbentuk. Swafoto tetap merupakan bukti privat meski tidak dicocokkan dengan templat.

## Uji ulang

Hasil akhir 50 + 4 + 1 = 55 uji lulus dengan peringatan deprekasi dependensi. Uji versi alternatif awal ditolak karena karyawan sintetis tanpa jadwal belum memberi alasan. Setelah alasan diberikan, lokasi tiruan dan swafoto kosong masing-masing ditolak. GPS dan swafoto sintetis lengkap menghasilkan ID kehadiran tanpa tantangan wajah. Hasil ini tidak menyatakan persetujuan akhir HR.

Hanya PostGIS baru sekali pakai dan data sintetis. Tidak mengubah konfigurasi produksi.

```sh
scripts/test-isolated.sh tests/test_config.py tests/test_biometrics_units.py tests/test_biometric_retention.py tests/test_biometric_feature_flag.py tests/test_biometric_verification_api.py tests/test_attendance_api.py::test_enrolled_employee_checks_in_without_biometric_when_feature_disabled tests/test_attendance_api.py::test_biometric_disabled_session_has_no_challenge tests/test_attendance_api.py::test_site_geofence_reject_and_review_allow_safe_check_in_retry tests/test_retention_jobs.py::test_biometric_template_job_skips_when_feature_disabled
scripts/test-isolated.sh tests/test_policy_runtime.py::test_biometric_policy_rejects_unavailable_service_and_stale_session tests/test_photo_proofs.py::test_manual_request_needs_supervisor_then_hr tests/test_photo_proofs.py::test_manual_signature_covers_shutter_time_session_and_image_digest tests/test_attendance_api.py::test_checkout_geofence_rejection_and_review_preserve_confirmed_check_in
scripts/test-isolated.sh tests/test_policy_runtime.py::test_approved_nonbiometric_path_still_checks_gps
```

## Laporan yang diminta untuk keputusan manusia

Simpan laporan lengkap di ruang terbatas. Lampirkan hanya kode berkas, versi, hasil agregat, peninjau dan tanggal di tiket. Jangan sertakan citra, embedding atau identitas peserta.

| Penanggung jawab | Bukti yang harus diisi sebelum persetujuan | Status |
|---|---|---|
| Pemilik model dan pemeriksa independen | Versi aplikasi dan model, checksum, ambang serta kriteria penerimaan yang ditetapkan sebelum uji. Pisahkan peserta kalibrasi dari evaluasi. Laporkan salah terima dibagi percobaan berbeda orang, salah tolak dibagi percobaan orang sama, jumlah gagal akuisisi, ukuran sampel dan interval kepercayaan per kondisi. | Belum diukur |
| Keamanan dan tim perangkat | Uji pengguna asli serta presentasi foto cetak, layar dan rekaman pada perangkat pilot, kamera dan pencahayaan berbeda. Laporkan serangan yang diterima per jenis dan pengguna asli yang ditolak beserta penyebut. Tinjau arah gerak dan kedipan. | Belum diukur |
| Petugas privasi dan hukum | Tujuan, dasar dan bukti persetujuan, pencabutan, alternatif, akses, periode simpan, penghapusan dan pemulihan cadangan. Tinjau tiket 10–12 serta prosedur ketika fitur dimatikan. | Belum disahkan |
| HR dan operasi | UAT masuk dan pulang, gagal verifikasi, perangkat rusak, jaringan putus, layanan mati sebelum sesi, pemeriksaan manual dan rekonsiliasi hasil akhir. Cantumkan lokasi pilot dan petugas yang bertanggung jawab. | Belum diuji di lapangan |

Keputusan akhir harus mengikat versi, konfigurasi, lingkup, masa berlaku dan penandatangan. Bila ada kegagalan, kembalikan BIOMETRIC_ENABLED=false, mulai ulang layanan, pastikan kesehatan model disabled dan gunakan kebijakan alternatif yang disahkan. Amankan audit dan jangan menghapus bukti dalam penahanan.
