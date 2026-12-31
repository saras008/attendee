# Pengumuman wajib dapat hilang dari kotak masuk

Status: needs-triage

Prioritas — Sedang

## Skenario dan dampak

Biarkan satu pengumuman aktif wajib konfirmasi belum dibaca, lalu terbitkan 50 lainnya dan baca semuanya. API membatasi 50 terbaru. Penghitung mobile bisa nol dan item lama tidak tersedia di kotak masuk.

## Bukti kode

- `app/announcements/api.py:67`
- `app/announcements/service.py:213–228`
- `mobile/lib/features/announcements/data/announcement_repository.dart:10`
- `mobile/lib/features/announcements/data/announcement_providers.dart:35`

## Usulan dan kriteria penerimaan

Hitung semua yang belum dibaca di server, tampilkan kewajiban konfirmasi dan sediakan paginasi. Uji 51 pengumuman aktif.

## Comments

Perbaikan lokal sudah diterapkan. Web dan mobile memuat halaman lanjutan. Badge mobile menghitung seluruh pesan yang dimuat.
