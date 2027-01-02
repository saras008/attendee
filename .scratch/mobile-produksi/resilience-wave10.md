# Gelombang 10 · Gangguan dan pemulihan layanan

1 Januari 2027 WIB · basis API 86b6f0a dengan perubahan lokal. Data sintetis, PostGIS dan Redis sekali pakai. Tidak ada layanan aktif yang dihentikan. Tidak ada perubahan skema, kredensial atau konfigurasi produksi.

## Koneksi dan kesiapan API

[Pengujian sambungan](../../tests/test_priority_queues.py) mengarahkan pemeriksaan dependensi ke soket loopback sementara yang menutup koneksi. Pengujian memakai PostGIS dan Redis lokal untuk fase sehat. Jalankan `bash scripts/test-isolated.sh --outage-drill` dari akar proyek. Sebanyak 11 tes lulus dalam 99,34 detik dengan dua peringatan deprekasi.

| Fase | Kesiapan | Liveness | Peringatan baru |
|---|---:|---:|---|
| Keduanya tersedia | 200 | 200 | Tidak ada |
| Database terputus | 503 | 200 | Database kritis |
| Database dan Redis terputus | 503 | 200 | Redis kritis |
| Keduanya tetap terputus | 503 | 200 | Tidak ada pengulangan |
| Database pulih, Redis masih terputus | 503 | 200 | Database pulih |
| Keduanya pulih | 200 | 200 | Redis pulih |

Respons kesiapan memakai no-store dan hanya status publik. Pengujian memeriksa daftar dependensi gagal secara internal serta transisi peringatan melalui riwayat monitor terpisah. Ini gangguan jalur probe. Pengalihan trafik antarhost dan pemulihan saat transaksi nyata masih memerlukan lingkungan khusus.

## Penyimpanan bukti dan pemulihan pengiriman

[Penulis bukti](../../app/services/attendance_evidence_service.py) kini membuat berkas sementara dalam direktori tujuan, melakukan flush dan fsync, lalu mengganti berkas final secara atomik. Disk penuh saat sinkronisasi atau penggantian mempertahankan isi lama. Pada jalur S3, kegagalan inisialisasi klien atau transfer menjadi galat sementara 503 dengan kode storage_unavailable. Kirim ulang identitas dan isi yang sama sesuai [kontrak 30](issues/30-penerimaan.md).

Sediakan bucket sebelum aktivasi staging atau produksi. Percobaan membuat bucket otomatis hanya berlaku di development atau test ketika pemeriksaan mengembalikan 404, di luar mode penerimaan tahan gangguan dan di luar R2. Mode produksi tetap memerlukan penyimpanan independen dan verifikasi baca balik.

Dua kegagalan awal direproduksi sebelum perubahan, yaitu penggantian lokal yang tidak atomik dan timeout inisialisasi S3. Setelah perbaikan, 24 tes lulus dengan satu peringatan deprekasi. [Kasus tambahan](../../tests/test_evidence_outage.py) menyimulasikan disk penuh, koneksi gagal, gagal tulis atau baca, pembacaan terpotong, byte tambahan dan timeout saat membaca aliran. Percobaan ulang setelah pemulihan berhasil, aliran baca ditutup dan berkas sementara dibersihkan. Penyimpanan memakai direktori sementara dan klien S3 tiruan. Pengujian ini belum mengukur pemulihan S3 nyata atau ketahanan saat listrik padam.

Pengulangan dengan lingkungan sintetis tanpa membaca .env proyek, tanpa impor fixture yang menghapus tabel dan tanpa akses database

```bash
root="$PWD"
work=$(mktemp -d)
(
  cp -R app "$work/"
  cp tests/test_evidence_outage.py tests/test_receipt_durability.py tests/test_sync_media_service.py "$work/"
  cd "$work" || exit 1
  env -i HOME="$work" PATH="$PATH" APP_ENV=test \
    BOOTSTRAP_ADMIN_PASSWORD="$(openssl rand -hex 24)" SECRET_KEY="$(openssl rand -hex 32)" \
    DATABASE_URL=postgresql+asyncpg://localhost:1/unused REDIS_URL=redis://localhost:1/0 \
    "$root/.venv/bin/python" -m pytest --noconftest -q --tb=short
)
```

Jika penyimpanan gagal, pertahankan antrean dan bukti, periksa ruang disk serta izin bucket dan tunggu pembacaan ulang berhasil sebelum mengizinkan konfirmasi. [Pengujian pemulihan sebelumnya](recovery-wave9.md) tetap terpisah. Satu temuan Ruff BLE001 yang sudah ada pada pembersihan bukti kedaluwarsa di luar fungsi penulisan belum diubah.
