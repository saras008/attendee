# 35 · Peninjauan perluasan

**Tahan distribusi.** Pilot 04 dan persetujuan nyata belum tersedia. Hasil lokal 38 dan pembanding waktu retry tidak mengesahkan kapasitas produksi. Tidak ada publikasi atau perubahan konfigurasi.

## Prosedur

```sh
.venv/bin/python -m scripts.pilot_rollout 35 --schema
.venv/bin/python -m scripts.pilot_rollout 35 --organization "$ORG" "$EXPANSION_JSON"
```

- Masukkan masukan lengkap [04](verification-04.md) ke `pilot` untuk dihitung ulang. Ikat kandidat produksi ke pasangan staging dengan build yang sama melalui `artifact_link`. Cocokkan hash dan setiap referensi bukti EV dengan register yang terproteksi. Lampirkan bukti P1 dalam `prerequisites` menurut nomor tiket dua digit pada PREREQUISITES di app/services/pilot_rollout.py.
- Tentukan target akun dan transaksi puncak dalam 10 menit. Ringkas hasil 38 ke `capacity` berurutan dari 50/50, 1000/300, 5000/1500 hingga 10000/3000 sejauh diperlukan untuk mencakup kedua target. Wajib setara produksi, retry inline, P95 maksimal 60 detik, selesai termasuk retry maksimal 600 detik dan seluruh transaksi serta retry direkonsiliasi. Lampirkan bukti latihan pemulihan di `rollback_drill`.
- Masukkan tahap selesai dalam `stages` beserta audit, ekspor 32 dan verifikasi autentikasi, absensi serta antrean. Ajukan `requested_percent` berurutan 5, 20, 50, 100 lalu null saat menutup evaluasi. Tinjau ulang bukti setiap tahap bersama Engineering, QA, Infrastruktur, Keamanan dan privasi, HR, Operasional lalu pemilik produk. Catat keputusan, kandidat, referensi berbeda dan waktu berzona setelah observasi terbaru. Mulai dengan `approvals` berupa objek kosong. Jika hanya persetujuan yang kurang, salin `scope_sha256` dari hasil ke setiap keputusan untuk [cakupan yang sama](ops-wave11.md). Verifikasi identitas dan keputusan di register resmi.
- Saat crash meningkat, bukti hilang, insiden berat atau indikator gagal, bekukan distribusi. Catat antrean dan versi aktif. Pulihkan layanan stabil atau nonaktifkan fitur terdampak lewat kontrol server yang sah tanpa melonggarkan keamanan. Uji login dan absensi, cocokkan bukti dan antrean, simpan audit serta perbarui observasi dan keputusan sebelum meninjau ulang. Pertahankan riwayat insiden.

## Verifikasi

[Laporan uji bersama](verification-04.md) mencakup simulasi penghentian pada 50% dan pemeriksaan ulang sesudah pemulihan, urutan tahap, kenaikan crash, persetujuan, P1 serta penolakan kapasitas sintetis atau tidak memadai. Simulasi hanya mengubah masukan lokal. Latihan operasional nyata dan pemeriksaan sumber bukti masih diperlukan. Kode 1 menahan keputusan dan 0 hanya membuka peninjauan manusia.

Gelombang 15 · [Kompatibilitas izin dan persetujuan](regression-wave15.md#kompatibilitas). Ekspor ulang izin lama dari pemeriksa 34. Jangan menambahkan waktu secara manual.
