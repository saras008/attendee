# Gelombang 4 · Replikasi dan verifikasi operasional

1 Januari 2027 WIB · data sintetis lokal. Tidak ada perubahan pada layanan aktif.
[Runbook](../../../docs/production-replica.md) memisahkan primary dan
standby, dengan alamat privat, aturan HBA berbasis IP, SCRAM, sertifikat SAN
IP, slot fisik dan akun terpisah untuk pembacaan bukti.

- `python3 scripts/drill_receipt_tls.py` lulus pada dua kontainer sementara
  PostGIS 16-3.4 dalam satu jaringan internal tanpa port host. Kredensial dan
  sertifikat baru dibuat dalam direktori sementara. Pembuatan slot dua kali
  aman, WAL streaming melalui TLS, pembacaan standby terverifikasi berhasil
  dan koneksi pembaca tanpa TLS ditolak. Kontainer serta jaringan dibersihkan.
- `python3 -m unittest tests.test_receipt_stack` meluluskan lima uji termasuk
  izin berkas, alamat publik, sertifikat salah alamat, cakupan dan usia
  cadangan, pemisahan penerima serta penolakan variabel ganda.
- `python -m pytest --noconftest -q tests/test_production_compose.py::test_effective_production_graph`
  lulus pada konfigurasi Compose sintetis. Ruff dan pemeriksaan sintaks shell lulus.

Pemeriksaan berkas dilakukan luring. Keberhasilan lokal belum membuktikan ACL,
konektivitas dua host nyata, pemulihan kunci, pemulihan arsip terpisah atau
penerimaan alarm oleh petugas. Tahan rilis hingga DBA, operasi dan pengelola
kunci memvalidasi bukti tersebut. Tinjau batas WAL 4 GB dengan data beban
nyata sebelum mengaktifkan slot. Bila restore atau replay gagal, pertahankan
primary, jangan beralih otomatis dan ikuti prosedur pemulihan terisolasi.
