# Pengajuan sendiri dapat hilang dari daftar mobile

Status: needs-triage

Prioritas — Tinggi

## Skenario dan dampak

Siapkan satu cuti pending milik supervisor disusul 200 pengajuan bawahan. API membatasi gabungan sebelum mobile memisahkan tab. Tab pribadi bisa kosong dan aksi pembatalan tidak tersedia dari daftar. Web juga dibatasi per filter, meski tautan ID dapat mengambil detail.

## Bukti kode

- `app/leave/service.py:193–220`
- `mobile/lib/features/leave/data/leave_repository.dart:23`
- `mobile/lib/features/leave/presentation/leave_screen.dart:219–222`
- `frontend/src/app/(portal)/leave/page.tsx:85–98`

## Usulan dan kriteria penerimaan

Pisahkan cakupan sebelum paginasi dan beri klien akses ke halaman berikutnya. Uji pembatalan dari tab pribadi dengan 201 data.

## Comments

Perbaikan lokal sudah diterapkan. API menyediakan offset dan limit. Web dan mobile memuat halaman lanjutan sebelum memisahkan pengajuan.
