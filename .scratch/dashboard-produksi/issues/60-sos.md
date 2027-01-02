# 60 · Verifikasi SOS hingga respons

Status: ready-for-agent

Prioritas: P0 · Fase 6 · SOS dan layanan yang mewajibkannya

Sumber: [Spesifikasi](../spec.md) Q10, Q13, Q16, Q89

Prasyarat: [50](50-notify.md), [54](54-service.md)

## Tujuan dan kondisi

Layanan Security merekam pemindaian dan transisi SOS dengan riwayat.

**Tujuan** — Kirim event segera ke pejabat piket dengan alarm, kanal alternatif, waktu respons dan eskalasi.

## Lingkup dan batas

Jaga urutan kejadian dan identitas petugas pada saat kejadian. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Gangguan satu kanal terlihat, SOS diterima dashboard dalam lima detik dan penyelesaian beralasan tercatat.
- [x] Uji pergantian petugas dan keterlambatan pengiriman lintas shift.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Alihkan ke prosedur piket yang disahkan dan pertahankan peristiwa tertunda.

## Titik pemeriksaan dan acuan uji

[app/guard/service.py](<../../../app/guard/service.py>) · [tests/test_guard_notifications.py](<../../../tests/test_guard_notifications.py>) · [app/guard/monitoring.py](<../../../app/guard/monitoring.py>)

## Bukti penyelesaian

[Bukti sintetis, batas dan pemulihan](../fase-6/security-55-60.md)

## Comments

[Verifikasi Fase 7](../fase-7/verifikasi-74.md) · Rotasi SOS lulus lokal, SLA lapangan tertunda.
