# Kesiapan produksi · 1 Januari 2027 WIB

**Keputusan sementara — tahan rilis.** Empat jalur paralel mengerjakan enam gelombang. Hanya 71 memenuhi seluruh pemeriksaan lokal. Lulus lokal tidak memberi izin aktivasi. Data sintetis dan pengujian lokal tidak menggantikan validasi di staging atau keputusan pemilik.

| Jalur | Gelombang 1 | Gelombang 2 | Bukti |
|---|---|---|---|
| Koordinator | 100 | 102, 103 | [Keamanan dan pemulihan](100-102-103.md) |
| Shifts | 71 | 107, 108 | [Sakelar](71.md) dan [pemeriksaan rilis](107-108.md) |
| Signals | 101 | 105, 109 | [Monitor, beban dan ketersediaan](101-105-109.md) |
| Attendance | 89 | 104 | [Antrean dan gangguan](89-104.md) |

## Gelombang 3

- [100 · Pemeriksaan dependensi dan gambar](w3-100.md). Pemindaian masih gagal pada Pillow.
- [106 · Kinerja dashboard dan portal](w3-106.md). Integritas transaksi terjaga, target latensi belum tercapai pada host bersama.
- [102 dan 103 · Pemulihan dan persetujuan peralihan](w3-102-103.md). Penjaga kunci independen dan bukti luar host masih diperlukan.
- [101, 107 dan 108 · Peringatan dan jalur rilis](w3-101-107-108.md). Perlu konfirmasi kanal eksternal, eksekusi CI dan pengujian perangkat.

Tidak ada perubahan pada status pengesahan modul. [Pelacak](../implementation-progress.md) mencatat 45 dari 114 tiket selesai lokal, 69 terbuka.

## Gelombang 4

[Deployment Compose](w4-compose.md) · [API dan kredensial](w4-api.md) · [Peran PostgreSQL](w4-roles.md) · [Replika TLS](w4-replica.md).

Konfigurasi sintetis dan latihan terisolasi lulus. Pemeriksaan produksi aktual dan keputusan pengesahan tetap terbuka. Langkah pertama menggunakan [peluncur](../../../scripts/production_compose.py) dalam mode check dengan berkas produksi di luar checkout.

## Gelombang 5

[Compose dua server](w5-compose.md) · [API dan web](w5-app.md) · [PostgreSQL](w5-db.md) · [Redis](w5-redis.md). Verifikasi fisik dan persetujuan rilis masih terbuka.

## Gelombang 6

[Simulasi gabungan](w6-compose.md) · [PostgreSQL](w6-db.md) · [Redis](w6-redis.md) · [HAProxy](w6-lb.md). Pengalihan data memerlukan isolasi dan keputusan operator. Rilis tetap ditahan.

## Gelombang 7 · Kinerja

[105 dan 106](w7-105-106.md) memenuhi target uji campuran lokal 20 siklus. Kapasitas staging dua host belum dibuktikan.

## Urutan berikutnya

1. Tuntaskan temuan pemindaian 100 dan validasi p95 dashboard serta portal di staging lewat [106](../issues/106-perf.md). Ulangi pengujian dengan artefak kandidat yang sama di staging. Jangan melewati pemeriksaan yang gagal.
2. Siapkan [replika fisik](../../../docs/mobile-receipts.md) untuk konfirmasi absensi dan SOS. Minta pemilik menetapkan [retensi](../issues/10-privacy.md). Uji pencadangan luar host dan pemulihan per kelas. Verifikasi penerimaan peringatan oleh petugas, kanal SOS pengganti, pemulihan antrean dan pembatalan rilis dengan perangkat yang didukung.
3. Jalankan CI kandidat, observasi ketersediaan, [UAT per peran](../issues/110-uat.md) dan [pilot](../issues/111-pilot.md) sesuai prasyarat. Catat [keputusan per modul](../issues/114-release.md). Matriks 03 tetap usulan. Aktivasi biometrik 14 tetap ditahan.
