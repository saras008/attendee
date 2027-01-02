# 04 · Evaluasi pilot tertutup

**Tahan pilot.** Alat lokal siap diuji. Belum ada izin nyata 34, pengamatan lapangan 14 hari, simulasi gangguan bersama HR atau pemeriksa independen. Tidak ada peserta ditambahkan.

## Prosedur

Dari akar repositori, dengan berkas terbatas di luar Git dan UUID organisasi yang diverifikasi terpisah, jalankan

```sh
.venv/bin/python -m scripts.pilot_rollout 04 --schema
.venv/bin/python -m scripts.pilot_rollout 04 --organization "$ORG" "$PILOT_JSON"
```

1. Salin hasil lengkap pemeriksaan 34 ke `permit`. Cocokkan kembali digest, kandidat dan bukti persetujuan dengan register asli. Pemeriksa lokal menguji format dan konsistensi, tidak mengautentikasi sumber.
2. Masukkan `days` berurutan dalam 14 jendela 24 jam bersebelahan dengan zona waktu eksplisit. Di tiap hari masukkan ekspor 32 dalam `metrics`, kandidat staging yang sama, jumlah peserta unik hari itu dan jumlah shift. Gunakan UUID samaran stabil sesuai organisasi dan 1–2 lokasi izin. Hari 1–3 mencakup 5–10 peserta, 4–7 sebanyak 15–25 dan 8–14 sebanyak 20–50 dalam batas izin. Sertakan shift malam dan kondisi jaringan buruk. Jangan menyalin transaksi antarhari. Bila transaksi lintas batas belum dapat direkonsiliasi, tahan dan telusuri sebelum melanjutkan.
3. Supervisor mencocokkan seluruh shift dengan antrean, penerimaan server dan bukti pemulihan. Saat simulasi gangguan, catat bukti terbatas, minta persetujuan pihak independen, periksa duplikasi dan minta HR mencocokkan sebelum penggajian. Rekam referensi EV ke `audit` per hari dan `emergency_drill` untuk latihan. Angka rekonsiliasi dan hasil pemeriksaan manusia harus diverifikasi pada register terpisah.
4. Periksa pembilang, penyebut, P95, insiden dan cakupan per hari, lokasi dan build. Status `hold` (kode 1) berlaku juga selama laporan belum lengkap. Untuk peninjauan harian, pisahkan kekurangan durasi dan cakupan dari insiden aktual. Bekukan kenaikan peserta saat insiden berat, autentikasi gagal, antrean terbuka atau Q18 gagal. Ikuti register risiko dan tinjau ulang sesudah pemulihan. `review_only` (0) hanya berarti siap ditelaah.

## Bukti lokal

Basis 0bab090 dengan perubahan ruang kerja. Kedua skema CLI berhasil dibuat. Perintah berikut lulus 22 tes sintetis, termasuk integrasi izin 34, periode masa depan, lokasi dan organisasi, tahapan, duplikasi, SEV-1 dan penahanan rekonsiliasi.

```sh
.venv/bin/python -m unittest tests.test_pilot_rollout tests.test_pilot_metrics tests.test_pilot_handoff
```

Simpan laporan dan register di penyimpanan terbatas. Jangan sertakan identitas petugas, koordinat, token, swafoto atau catatan mentah.

Gelombang 11 · Pemeriksa pilot dan perluasan menolak kunci JSON ganda termasuk dalam objek bersarang. Lihat [uji masukan](../../tests/test_rollout_input.py).

Gelombang 15 · [Kompatibilitas izin dan persetujuan](regression-wave15.md#kompatibilitas). Ekspor ulang izin lama dari pemeriksa 34. Jangan menambahkan waktu secara manual.
