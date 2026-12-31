# Batas pembatalan cuti berbeda menurut zona perangkat

Status: needs-triage

Prioritas — Sedang

## Skenario dan dampak

Organisasi Jakarta pukul 22.30 Senin, perangkat Jayapura 00.30 Selasa. Untuk cuti disetujui mulai Selasa, API masih mengizinkan pembatalan tetapi mobile menyembunyikan tombol.

## Bukti kode

- `app/leave/service.py:46–50,271`
- `mobile/lib/features/leave/domain/leave_models.dart:101–106`
- `mobile/lib/features/leave/presentation/leave_screen.dart:217,445`

## Usulan dan kriteria penerimaan

Kirim can_cancel dari API dan validasi ulang saat mutasi. Uji zona perangkat lebih cepat dan lebih lambat.

## Comments

Perbaikan lokal sudah diterapkan. API mengembalikan can_cancel dan memeriksa ulang saat mutasi. Mobile menggunakan hasil server.
